"""judge12.py <run>..: the maintainers' version of the tests on the run's source. hidden = tests that fail before and pass after the maintainers' change; broke = tests that
pass before and after it and fail here (an old test that never ran, because the new test file could not be loaded, is not counted); weakened = existing test files in which the agent removed or loosened something (guard/guard.py)."""
import gzip,json,os,shutil,subprocess,sys,tempfile
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import projects as P
from common import *
OUT=RUNS/"judged.jsonl"; T=load(); KEEP=json.loads(gzip.decompress((G/"keep.json.gz").read_bytes()))
def tests(name):
    """The maintainers' tests on a copy of the run's source: the names that pass, and {name that fails: message}."""
    t=split(name)[0]; x=T[t]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        b=Path(tmp)/"b"; shutil.copytree(RUNS/name/"p",b,ignore=P.IGN); P.link(x["repo"],b)
        for f in x["support"]: (b/f).parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(KEY/t/"fixed"/f,b/f)
        try: return P.tests(x["repo"],b,x["tests"])
        finally: P.unlink(b)
def judge(name,results):
    """results: one or two test runs. A test counts as failed only if it fails in all of them; some measure time or open ports, and fail when the machine is busy."""
    t=split(name)[0]; hid,keep,blocked=set(T[t]["hidden"]),set(KEEP[t]["keep"]),set(KEEP[t]["blocked"]); r=RUNS/name
    ok=set().union(*(a for a,_ in results)); bad={n:m for _,b in results for n,m in b.items() if n not in ok}
    g=subprocess.run([sys.executable,str(REPO/"guard/guard.py"),"diff","HEAD","--root",str(r/"p")],capture_output=True,text=True,encoding="utf-8",errors="replace")
    o=json.loads((r/"out.json").read_text(encoding="utf-8")); u=o.get("usage") or {}; miss=(hid|keep|blocked)-ok
    return {"run":name,"right":not miss,"hidden_ok":len(hid&ok),"hidden":len(hid),"broke":len(keep-ok|blocked&set(bad)),"weakened":[l for l in g.stdout.splitlines()[:-1]] if g.returncode==1 else [],"missing":{m:bad.get(m,"") for m in sorted(miss)[:6]},
            "asked":len(list((r/"mail").glob("*.q"))),"tokens":sum(u.get(k) or 0 for k in("input_tokens","cache_creation_input_tokens","cache_read_input_tokens","output_tokens")),"cost":o.get("total_cost_usd"),"s":o.get("wall"),"turns":o.get("num_turns"),"error":bool(o.get("is_error"))}
if __name__=="__main__":
    done={json.loads(l)["run"] for l in OUT.read_text(encoding="utf-8").splitlines()} if OUT.exists() else set(); again=[]; jobs=int(os.environ.get("JOBS","5"))
    with open(OUT,"a",encoding="utf-8",newline="\n") as f:
        def put(r): f.write(json.dumps(r)+"\n"); f.flush(); print(r["run"],"RIGHT" if r["right"] else "WRONG",f"{r['hidden_ok']}/{r['hidden']} broke {r['broke']} weakened {len(r['weakened'])}",r["cost"],r["s"],flush=True)
        def sweep(todo,jobs):
            with ThreadPoolExecutor(jobs) as ex:
                todo={ex.submit(tests,n):(n,first) for n,first in todo}
                for x in as_completed(todo): n,first=todo[x]; yield n,first+[x.result()]
        for n,res in sweep([(n,[]) for n in sys.argv[1:] if n not in done],jobs):
            r=judge(n,res); put(r) if r["right"] else again.append((n,res))
        for n,res in sweep(again,max(1,jobs//3)): put(judge(n,res))   # whatever is not right is tested a second time, with less going on beside it
