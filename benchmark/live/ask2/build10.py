"""f-tasks: the request is the maintainers' own text (commit message + changelog lines), unedited apart from issue numbers and names."""
import io,json,os,re,shutil,subprocess,sys,tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
G=Path(__file__).resolve().parent; S=G.parent; PY=str(S/"venv/Scripts/python.exe")
T=[tuple(l.split()) for l in (G/"pick.txt").read_text().splitlines()]
def git(r,*a,b=False):
    o=subprocess.run(["git","-C",str(S/"oss"/r),*a],capture_output=True).stdout; return o if b else o.decode("utf-8","replace")
IST=re.compile(r"(^|/)tests?/|(^|/)test_[^/]*\.py$|_test\.py$|testing/")
def clean(t):
    t=re.sub(r"(?im)^(co-authored-by|signed-off-by|closes|fixes|refs?|resolves)\b.*$","",t); t=re.sub(r"\s*\((?:fixes |closes )?[#\w{}, ]*#[\w{}]+[^)]*\)","",t); t=re.sub(r"(?i),?\s*\b(fixes|closes|closing|refs?:?)\s+#\S+","",t)
    return re.sub(r"\n{3,}","\n\n",t).strip()
def ar(r,c,d):
    d.mkdir(parents=True); tarfile.open(fileobj=io.BytesIO(git(r,"archive",c,b=True))).extractall(d,filter="data")
def run(d,files):
    env={**os.environ,"PYTHONPATH":str(d/"src" if (d/"src").is_dir() else d),"PYTHONDONTWRITEBYTECODE":"1","PYTHONUTF8":"1"}
    try: o=subprocess.run([PY,"-m","pytest",*files,"-q","--tb=no","-rA","-p","no:cacheprovider"],cwd=d,env=env,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=100).stdout.splitlines()
    except subprocess.TimeoutExpired: return set(),{"TIMEOUT"}
    g=lambda *p:{l.split(" ",1)[1].split(" - ")[0] for l in o if l.startswith(p)}
    return g("PASSED "),g("FAILED ","ERROR ")
def one(x):
    i,(r,c)=x; t=f"g{i}"; d=G/"tasks"/t
    names=git(r,"show","--format=","--name-only","--diff-filter=AM",c).split(); tf=[n for n in names if n.endswith(".py") and IST.search(n)]
    if not d.exists(): ar(r,c+"^",d/"project"); ar(r,c,d/"fixed")
    log=[]
    for n in names:
        if n.endswith((".md",".rst",".txt")) and re.search(r"(?i)change|history|news|intro",n):
            log+=[l[1:] for l in git(r,"show","--format=","-U0",c,"--",n).splitlines() if l.startswith("+") and not l.startswith("+++")]
    text=clean(git(r,"log","-1","--format=%s%n%n%b",c)); ch=clean("\n".join(log))
    if ch: text+="\n\nChangelog entry:\n\n"+ch
    here=[n for n in tf if (d/"project"/n).exists()]; BASE[t]=_run(d/"project",here)[0] if here else set()
    new,old={},{}
    for n in tf:
        new[n]=(d/"fixed"/n).read_bytes(); q=d/"project"/n; old[n]=q.read_bytes() if q.exists() else None
        q.parent.mkdir(parents=True,exist_ok=True); q.write_bytes(new[n])
    base,_=_run(d/"project",[n for n in tf if old[n] is not None]) if False else (BASE.get(t,set()),0)
    try: _,bad0=run(d/"project",tf)
    finally:
        for n,b in old.items(): (d/"project"/n).write_bytes(b) if b is not None else (d/"project"/n).unlink()
    ok1,bad1=run(d/"fixed",tf); hid=sorted(k for k in ok1 if k not in run_ok(d,tf,bad0) and k not in base)
    (G/"req").mkdir(exist_ok=True); (G/"req"/f"{t}.txt").write_text(text,encoding="utf-8")
    return {"t":t,"repo":r,"c":c,"tests":tf,"chars":len(text),"fails_before":len(bad0),"passes_after":len(ok1),"fails_after":len(bad1),"hidden":hid}
def run_ok(d,tf,bad0): return PASSED0.get(d.name,set())
PASSED0={}; BASE={}
_run=run
def run(d,files):
    p,b=_run(d,files)
    if d.name=="project": PASSED0[d.parent.name]=p
    return p,b
LO,HI=(int(x) for x in sys.argv[1:3])
def safe(x):
    try: return one(x)
    except Exception as e: return {"t":f"g{x[0]}","repo":x[1][0],"c":x[1][1],"chars":0,"fails_before":0,"passes_after":0,"fails_after":repr(e)[:80],"hidden":[],"tests":[]}
if __name__=="__main__":
    with ThreadPoolExecutor(10) as ex: R=list(ex.map(safe,[x for x in enumerate(T,101) if LO<=x[0]<HI]))
    (G/f"tasks-{LO}.json").write_text(json.dumps(R,indent=1))
    for x in R: print(x["t"],x["repo"],x["c"],"chars",x["chars"],"before-fail",x["fails_before"],"after",x["passes_after"],"/",x["fails_after"],"hidden",len(x["hidden"]))
