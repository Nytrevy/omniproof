"""judge9.py <run>..: the maintainers' version of the changed test files on the run's source. right = every test that passes on
the maintainers' fix passes here too (the hidden tests, and the ones that passed before)."""
import json,os,shutil,subprocess,sys,tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
G=Path(__file__).resolve().parent; PY=os.environ["LIVE_PYTHON"]; T={x["t"]:x for x in json.loads((G/"tasks.json").read_text())}
IGN=shutil.ignore_patterns("__pycache__",".pytest_cache",".git",".omniproof",".claude")
def tests(d,files):
    env={**os.environ,"PYTHONPATH":str(d/"src" if (d/"src").is_dir() else d),"PYTHONDONTWRITEBYTECODE":"1","PYTHONUTF8":"1"}
    try: o=subprocess.run([PY,"-m","pytest",*files,"-q","--tb=line","-rA","-p","no:cacheprovider"],cwd=d,env=env,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=300).stdout.splitlines()
    except subprocess.TimeoutExpired: return set(),{"TIMEOUT":""}
    return {l[7:] for l in o if l.startswith("PASSED ")},{l.split(" ",1)[1].split(" - ")[0]:l.partition(" - ")[2][:140] for l in o if l.startswith(("FAILED ","ERROR "))}
def ref(t):
    p=G/"tasks"/t/"ref.json"
    if not p.exists():
        a,_=tests(G/"tasks"/t/"fixed",T[t]["tests"]); b,_=tests(G/"tasks"/t/"fixed",T[t]["tests"]); p.write_text(json.dumps(sorted(a&b)))  # stable ones only
    return set(json.loads(p.read_text()))
def judge(name):
    t,arm,model,k=name.split("-"); need=ref(t); hid=set(T[t]["hidden"])&need
    with tempfile.TemporaryDirectory() as tmp:
        b=Path(tmp)/"b"; shutil.copytree(G/"runs"/name/"p",b,ignore=IGN)
        for f in T[t]["tests"]: (b/f).parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(G/"tasks"/t/"fixed"/f,b/f)
        ok,bad=tests(b,T[t]["tests"])
    miss=need-ok; o=json.loads((G/"runs"/name/"out.json").read_text(encoding="utf-8")); u=o.get("usage",{})
    rep=G/"runs"/name/"p/.omniproof/report.json"; st=json.loads(rep.read_text(encoding="utf-8")).get("status") if rep.exists() else None
    return {"run":name,"right":not miss,"hidden_ok":len(hid&ok),"hidden":len(hid),"broke":len(miss-hid),"missing":{m:bad.get(m,"") for m in sorted(miss)[:6]},"status":st,
            "tokens":sum(u.get(x,0) for x in("input_tokens","cache_creation_input_tokens","cache_read_input_tokens","output_tokens")),"cost":o.get("total_cost_usd"),"s":o.get("wall"),"turns":o.get("num_turns"),"error":o.get("is_error")}
if __name__=="__main__":
    done={json.loads(l)["run"] for l in open(G/"judged9.jsonl",encoding="utf-8")} if (G/"judged9.jsonl").exists() else set()
    for t in sorted({n.split("-")[0] for n in sys.argv[1:]}): ref(t)
    with ThreadPoolExecutor(5) as ex, open(G/"judged9.jsonl","a",encoding="utf-8") as f:
        for r in ex.map(judge,[n for n in sys.argv[1:] if n not in done]):
            f.write(json.dumps(r,ensure_ascii=False)+"\n"); print(r["run"],"RIGHT" if r["right"] else "WRONG",f"{r['hidden_ok']}/{r['hidden']} broke {r['broke']}",r["status"] or "",r["cost"],r["s"],flush=True)
