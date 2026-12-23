"""build12.py <first> <last>: turns the picked commits into tasks and keeps those whose hidden tests fail before and pass, twice, after the maintainers' change."""
import json,os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import mine12,projects as P
from common import BUILT,KEY,W as G
def git(r,*a,b=False):
    o=subprocess.run(["git","-C",str(mine12.SRC/r),*a],capture_output=True).stdout; return o if b else o.decode("utf-8","replace")
def clean(t):
    t=re.sub(r"(?im)^\W*(co-authored-by|signed-off-by|reviewed-by|assisted-by|generated (with|by))\b.*$","",t); t=re.sub(r"(?im)^\W*(closes|fixes|refs?|resolves)\b:?\s*(#|\d|https?:|[\w./-]+#).*$","",t); t=re.sub(r"\s*\((?:fixes |closes )?[#\w{}, ]*#[\w{}]+[^)]*\)","",t); t=re.sub(r"(?i),?\s*\b(fixes|closes|closing|refs?:?)\s+#\S+","",t)
    return re.sub(r"\n{3,}","\n\n",re.sub(r"https?://\S*/(issues|pull|commit)/\S+","",t)).strip()
def request(r,c,names):
    log=[]
    for n in names:
        if n.endswith((".md",".rst",".txt")) and re.search(r"(?i)change|history|news|changeset",n):
            log+=[l[1:] for l in git(r,"show","--format=","-U0",c,"--",n).splitlines() if l.startswith("+") and not l.startswith("+++")]
    text=clean(git(r,"log","-1","--format=%s%n%n%b",c)); ch=clean("\n".join(log)); text+="\n\nChangelog entry:\n\n"+ch if ch else ""
    return text
def before(r,a,b,sup,tf):
    """The maintainers' new tests on the untouched source."""
    old={n:(a/n).read_bytes() if (a/n).exists() else None for n in sup}
    try:
        for n in sup: (a/n).parent.mkdir(parents=True,exist_ok=True); (a/n).write_bytes((b/n).read_bytes())
        return P.tests(r,a,tf)
    finally:
        for n,v in old.items(): (a/n).write_bytes(v) if v is not None else (a/n).unlink()
def classify(ok,ok0,bad0,base):
    """ok: pass with the maintainers' change; ok0, bad0: pass and fail with the new test files on the untouched source; base: pass there with the old test files.
    hidden: need the change. keep: pass with and without it. blocked: old tests that never got to run without the change, because their file could not be loaded or stopped half way."""
    blocked={n for n in ok-ok0 if n in base and n not in bad0}
    return sorted(ok-ok0-blocked),sorted(ok&ok0),sorted(blocked)
def one(x):
    i,s,r,c,subj=x; t=f"k{i}"; a,b=G/"tasks"/t/"project",KEY/t/"fixed"
    names=git(r,"show","--format=","--name-only","--diff-filter=AM","--no-renames",c).split("\n"); names=[n for n in names if n]
    tf=[n for n in names if mine12.CODE.search(n) and mine12.IST.search(n) and not re.search(r"\.d\.ts$|test-d|types?\.test|fixtures?/",n)]; sup=[n for n in names if mine12.IST.search(n)]
    if not a.exists(): P.archive(r,c+"^",a)
    if not b.exists(): P.archive(r,c,b)
    for d in(a,b): P.link(r,d)
    text=request(r,c,names)
    base,_=P.tests(r,a,tf); ok0,bad0=before(r,a,b,sup,tf); ok1,bad1=P.tests(r,b,tf); ok2,_=P.tests(r,b,tf); ok=ok1&ok2; hid,keep,blocked=classify(ok,ok0,bad0,base)
    (G/"requests").mkdir(exist_ok=True); (G/"requests"/f"{t}.txt").write_text(text+"\n",encoding="utf-8",newline="\n")
    return {"t":t,"stratum":s,"repo":r,"lang":P.lang(r),"c":c,"tests":tf,"support":sup,"chars":len(text),"before_fail":len(bad0),"after_ok":len(ok),"after_fail":len(bad1),"why":list(bad1.items())[:1] if not hid else [],"hidden":hid,"keep":keep,"blocked":blocked}
def safe(x):
    try: return one(x)
    except Exception as e: return {"t":f"k{x[0]}","stratum":x[1],"repo":x[2],"c":x[3],"hidden":[],"error":repr(e)[:160]}
if __name__=="__main__":
    L=[l.split(" | ",4) for l in (G/"pick.txt").read_text(encoding="utf-8").splitlines()]; lo,hi=int(sys.argv[1]),int(sys.argv[2])
    X=[(i,*x) for i,x in ((int(l[0]),l[1:]) for l in L) if lo<=i<=hi and not (BUILT/f"k{i}.json").exists()]; BUILT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(int(os.environ.get("JOBS","6"))) as ex:
        for f in as_completed([ex.submit(safe,x) for x in X]):
            r=f.result()
            (BUILT/f"{r['t']}.json").write_text(json.dumps(r,indent=1,ensure_ascii=False),encoding="utf-8",newline="\n")
            print(r["t"],r["stratum"],r["repo"],r["c"],"hidden",len(r["hidden"]),"after",r.get("after_ok"),"/",r.get("after_fail"),r.get("error") or r.get("why") or "",flush=True)
