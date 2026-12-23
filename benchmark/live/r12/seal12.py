"""seal12.py <repo>..: takes the projects' own newer source out of the shared environments (it holds the answers) and keeps the dependencies.
Version files that a build generates are kept apart: the tasks get them back. seal12.py caches: empties the test runner caches there, which name the files of earlier runs."""
import json,os,re,shutil,subprocess,sys
from pathlib import Path
from common import KEY as K,SRC
from projects import ENV,JS
KEY=K/"envsrc"
def seal(r):
    e=ENV/r; out=KEY/r
    if (e/".sealed").exists() or not (e/".ok").exists(): return "skip"
    out.mkdir(parents=True,exist_ok=True); n=0
    if r in JS:
        def walk(d):
            nonlocal n
            for c in list(d.iterdir()):
                if c.name in("node_modules",".ok"): continue
                if c.is_dir() and (d==e or d.parent==e or d.parent.parent==e) and any((c/x).exists() for x in("node_modules",)) or (c.is_dir() and d==e and any(c.glob("*/node_modules"))): walk(c); continue
                t=out/c.relative_to(e); t.parent.mkdir(parents=True,exist_ok=True); shutil.move(str(c),str(t)); n+=1
        walk(e)
        for p in e.glob(f"node_modules/.pnpm/{r}@*"): shutil.move(str(p),str(out/p.name)); n+=1   # a published copy may hold the fix too
    else:
        sp=e/"venv/Lib/site-packages"; names=set(); tracked=set(subprocess.run(["git","-C",str(SRC/r),"ls-tree","-r","--name-only","HEAD"],capture_output=True,text=True).stdout.split())
        for di in sp.glob("*.dist-info"):
            u=di/"direct_url.json"
            if u.exists() and (e/"tree").as_uri().lower() in json.loads(u.read_text())["url"].lower():
                names={l.split(",")[0].split("/")[0] for l in (di/"RECORD").read_text(encoding="utf-8").splitlines() if ".dist-info" not in l and not l.startswith("..")}
        norm=lambda x:re.sub(r"[-_.]+","-",x).lower()
        for di in sp.glob("*.dist-info"):
            if norm(di.name.rsplit("-",1)[0].removesuffix(".dist"))==norm(r) or norm(di.name[:-10].rsplit("-",1)[0])==norm(r): names|={l.split(",")[0].split("/")[0] for l in (di/"RECORD").read_text(encoding="utf-8").splitlines() if ".dist-info" not in l and not l.startswith("..")}
        for m in names:
            p=sp/m
            if not p.exists(): continue
            for v in p.rglob("*version*.py") if p.is_dir() else []:
                rel=v.relative_to(sp).as_posix()
                if rel not in tracked and "src/"+rel not in tracked: k=e/"generated"/v.relative_to(sp); k.parent.mkdir(parents=True,exist_ok=True); shutil.copy(v,k)
            shutil.move(str(p),str(out/m)); n+=1
        if (e/"tree").exists(): shutil.move(str(e/"tree"),str(out/"tree"))
        (e/".sealed").touch(); return f"moved {n} {sorted(names)} generated {[x.relative_to(e/'generated').as_posix() for x in (e/'generated').rglob('*.py')]}" if n else "NOTHING FOUND"
    (e/".sealed").touch(); return f"moved {n}"
def caches():
    """Vitest writes into node_modules, which the runs share. Before the first run it is emptied; what later runs leave there are names of test files, not of tests."""
    n=0
    for c in ENV.glob("*/node_modules/.vite*"): shutil.rmtree(c); n+=1
    return n
if sys.argv[1:]==["caches"]: print("caches removed:",caches())
else:
    for r in sys.argv[1:]: print(r,seal(r),flush=True)
