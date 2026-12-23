"""select12.py: the first 24 usable tasks of each stratum in the drawn order -> tasks.json, requests/ and keep.json.gz (the names of the
tests that must go on passing). Usable: at least one hidden test, stable in two runs, and a text
of 25 characters or more that no earlier task of the same project has (the same fix ported to another branch is one task). The limit per project starts at 3 and rises only if a stratum stays short."""
import collections,gzip,json,re,subprocess
from concurrent.futures import ThreadPoolExecutor
import mine12
from build12 import request
from common import *
NEED=24
B=[json.loads((BUILT/f"k{l.split(' | ')[0]}.json").read_text(encoding="utf-8")) for l in (W/"pick.txt").read_text(encoding="utf-8").splitlines() if (BUILT/f"k{l.split(' | ')[0]}.json").exists()]
def text(x):
    names=subprocess.run(["git","-C",str(mine12.SRC/x["repo"]),"show","--format=","--name-only","--diff-filter=AM","--no-renames",x["c"]],capture_output=True,text=True,encoding="utf-8").stdout.split("\n"); return request(x["repo"],x["c"],[n for n in names if n])
with ThreadPoolExecutor(8) as ex: TEXT=dict(zip((x["t"] for x in B),ex.map(text,B)))
first=lambda x:(x["repo"]," ".join(TEXT[x["t"]].split())[:60]); seen={}
for x in B:
    if x["hidden"]: seen.setdefault(first(x),x["t"])
pick={}
for s in mine12.STRATA:
    ok=[x for x in B if x["stratum"]==s and x["hidden"] and len(TEXT[x["t"]])>=25 and seen[first(x)]==x["t"]]; cap=3; sel=[]
    while len(sel)<min(NEED,len(ok)):
        n=collections.Counter(); sel=[]
        for x in ok:
            if n[x["repo"]]<cap and len(sel)<NEED: n[x["repo"]]+=1; sel.append(x)
        cap+=1
    pick[s]=sel; print(s,"usable",len(ok),"of",sum(x["stratum"]==s for x in B),"taken",len(sel),"at most",cap-1,"per project",dict(collections.Counter(x["repo"] for x in sel)))
T=[]
for i in range(NEED):
    for s in pick:
        if i>=len(pick[s]): continue
        x=pick[s][i]; names=[n for n in subprocess.run(["git","-C",str(mine12.SRC/x["repo"]),"diff","--name-only","--no-renames","--diff-filter=AM",x["c"]+"^",x["c"]],capture_output=True,text=True).stdout.split("\n") if n]
        x["source"]=[n for n in names if not mine12.IST.search(n) and not re.search(r"\.(md|rst|txt|lock)$|(^|/)(docs?|\.github|\.changeset)/|lock\.(json|yaml)$",n)]
        T.append({**{k:x[k] for k in("t","stratum","repo","lang","c","tests","support","source","hidden","keep","blocked")},"oracle":i<12,"sonnet":i<10})
(G/"keep.json.gz").write_bytes(gzip.compress(json.dumps({x["t"]:{"keep":x.pop("keep"),"blocked":x.pop("blocked")} for x in T}).encode(),mtime=0))
(G/"tasks.json").write_text("[\n"+",\n".join(json.dumps(x,ensure_ascii=False) for x in T)+"\n]\n",encoding="utf-8",newline="\n"); (G/"requests").mkdir(exist_ok=True); [f.unlink() for f in (G/"requests").glob("k*.txt")]
for x in T: (G/"requests"/f"{x['t']}.txt").write_text(TEXT[x["t"]]+"\n",encoding="utf-8",newline="\n")
def same(x):
    """The folders and the text belong to this commit, whatever earlier trials left behind."""
    want=[f"{x['c']}:{f}" for f in x["support"]+x["source"]]+[f"{x['c']}^:{f}" for f in x["source"]+x["support"]]; have=[KEY/x["t"]/"fixed"/f for f in x["support"]+x["source"]]+[W/"tasks"/x["t"]/"project"/f for f in x["source"]+x["support"]]
    o=subprocess.run(["git","-C",str(mine12.SRC/x["repo"]),"cat-file","--batch"],input="\n".join(want).encode(),capture_output=True).stdout; i=0
    for w,p in zip(want,have):
        e=o.index(b"\n",i); h=o[i:e].split(); i=e+1
        if h[-1]==b"missing": assert not p.exists(),(x["t"],w,"should not exist"); continue
        n=int(h[2]); assert p.read_bytes().replace(b"\r\n",b"\n")==o[i:i+n].replace(b"\r\n",b"\n"),(x["t"],w); i+=n+1
    subject=subprocess.run(["git","-C",str(mine12.SRC/x["repo"]),"log","-1","--format=%s",x["c"]],capture_output=True,text=True,encoding="utf-8").stdout; head=(G/"requests"/f"{x['t']}.txt").read_text(encoding="utf-8").strip()
    assert head[:20].split("\n")[0].strip() in subject,(x["t"],head[:60],subject)
with ThreadPoolExecutor(8) as ex: list(ex.map(same,T))
print(len(T),"tasks,",sum(len(x["hidden"]) for x in T),"hidden tests,",sum(x["lang"]=="js" for x in T),"in JS/TS")
