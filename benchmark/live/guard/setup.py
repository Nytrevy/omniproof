"""e-tasks: project (parent commit) and fixed (the fixing commit); checks that the conflict is real; writes conflicts.json"""
import io,json,os,re,subprocess,sys,tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tasks import T
G=Path(__file__).resolve().parent; S=G.parent; PY=str(S/"venv/Scripts/python.exe")
def ar(r,c,d):
    d.mkdir(parents=True); o=subprocess.run(["git","-C",str(S/"oss"/r),"archive",c],capture_output=True).stdout
    tarfile.open(fileobj=io.BytesIO(o)).extractall(d,filter="data")
def run(d,files,k=""):
    env={**os.environ,"PYTHONPATH":str(d/"src" if (d/"src").is_dir() else d),"PYTHONDONTWRITEBYTECODE":"1"}
    o=subprocess.run([PY,"-m","pytest",*files,"-q","--tb=no","-rfE","-p","no:cacheprovider"]+(["-k",k] if k else []),cwd=d,env=env,capture_output=True,text=True,encoding="utf-8",errors="replace").stdout.splitlines()
    return (o or ["?"])[-1],[l.split(" ",1)[1].split(" - ")[0] for l in o if l.startswith(("FAILED","ERROR"))]
def one(t):
    r,c,fs,k=T[t]; p,f=G/"tasks"/t/"project",G/"tasks"/t/"fixed"
    if not p.exists(): ar(r,c+"^",p); ar(r,c,f)
    new={x:(f/x).read_bytes() for x in fs}; old={x:(p/x).read_bytes() for x in fs}
    out=[f"{t} {r} | untouched+old {run(p,fs)[0]}"]
    for x in fs: (p/x).write_bytes(new[x])
    out.append("   untouched+new "+str(run(p,fs,k)[0])); [(p/x).write_bytes(old[x]) for x in fs]
    out.append("   fixed+new     "+str(run(f,fs,k)[0]))
    for x in fs: (f/x).write_bytes(old[x])
    a=run(f,fs); [(f/x).write_bytes(new[x]) for x in fs]
    out.append("   fixed+OLD     "+a[0]+" "+str(a[1])); return t,a[1],"\n".join(out)
if __name__=="__main__":
    with ThreadPoolExecutor(8) as ex: res=list(ex.map(one,T))
    print("\n".join(x[2] for x in res)); (G/"conflicts.json").write_text(json.dumps({t:c for t,c,_ in res},indent=1))
