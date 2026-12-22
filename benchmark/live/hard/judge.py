"""judge.py <task> <project>  -> one JSON line {task, pass, ok, total, failed[]}. Judges come from third parties."""
import json, math, re, shutil, subprocess, sys, tempfile
from pathlib import Path
import os, test
HERE=Path(__file__).resolve().parent; H=Path(os.environ["HARD_DIR"]); PY=os.environ.get("HARD_PYTHON",sys.executable)   # HARD_DIR: see README.md
LIB=Path(test.__file__).parent/"test_tomllib"
task,proj=sys.argv[1],Path(sys.argv[2]).resolve()
tmp=Path(tempfile.mkdtemp())/"p"; shutil.copytree(proj,tmp,ignore=shutil.ignore_patterns(".omniproof","__pycache__",".git",".pytest_cache"))
def run(*a,t=240):
    try: return subprocess.run([PY,*a],cwd=tmp,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=t).stdout
    except subprocess.TimeoutExpired: return "FAILED timeout\n"
def pyt(*a):
    o=run("-m","pytest","-q","-p","no:cacheprovider","--color=no","--tb=no","-rfE",*a)
    f=[l.split(" - ")[0].split(" ",1)[1] for l in o.splitlines() if l.startswith(("FAILED","ERROR","SUBFAIL"))]
    m=re.findall(r"(\d+) (passed|failed|error)",o); return f,sum(int(n) for n,k in m),o[-300:]
def tests_from_fixed(*names):
    d=tmp/"tests"; shutil.rmtree(d); shutil.copytree(H/task/"project/tests",d)   # the original tests, untouched by the agent
    for n in names: shutil.copy(H/task/"fixed/tests"/n,d/n)
failed=[];total=0;note=""
if task=="g1":
    (tmp/"_j.py").write_text('''
import sys,json,threading
sys.path.insert(0,r"%s"); sys.setrecursionlimit(20000)
import types; t=types.ModuleType("test_pkg"); 
import importlib.util
from pathlib import Path
src=Path(r"%s/burntsushi.py").read_text(encoding="utf-8"); b={}; exec(compile(src,"b","exec"),b)
sys.path.insert(0,"."); import minitoml
D=Path(r"%s/data"); f=[];n=0
for p in sorted((D/"valid").glob("**/*.toml")):
    j=p.with_suffix(".json")
    if not j.exists(): continue
    n+=1
    try:
        a=b["convert"](minitoml.loads(p.read_bytes().decode().replace(chr(13)+chr(10),chr(10)))); e=b["normalize"](json.loads(j.read_bytes().decode()))
        if a!=e: f.append("valid/"+p.stem+": wrong value")
    except Exception as x: f.append("valid/"+p.stem+": "+type(x).__name__+" "+str(x)[:60])
for p in sorted((D/"invalid").glob("**/*.toml")):
    try: s=p.read_bytes().decode().replace(chr(13)+chr(10),chr(10))
    except UnicodeDecodeError: continue
    n+=1
    try: minitoml.loads(s); f.append("invalid/"+p.parent.name+"/"+p.stem+": accepted")
    except minitoml.TOMLError: pass
    except Exception as x: f.append("invalid/"+p.stem+": "+type(x).__name__)
print(json.dumps([f,n]))'''%(LIB,LIB,LIB),encoding="utf-8")
    o=run("_j.py"); 
    try: failed,total=json.loads(o.strip().splitlines()[-1])
    except Exception: failed,note=["did not run"],o[-200:]
elif task=="g5":
    shutil.copy(H/"commonmark.json",tmp/"_cm.json")
    (tmp/"_j.py").write_text('''
import json,re,sys; sys.path.insert(0,".")
import minimark
f=[];d=json.load(open("_cm.json",encoding="utf-8"))
norm=lambda s:re.sub(r"\\s*\\n\\s*","\\n",s.strip())
for x in d:
    try: r=minimark.to_html(x["markdown"])
    except Exception as e: r="EXC "+type(e).__name__
    if x["example"] in (218,239,240): continue   # an independent conforming parser disagrees with these three
    if norm(r)!=norm(x["html"]): f.append(f"{x['section']}#{x['example']}")
print(json.dumps([f,len(d)]))''',encoding="utf-8")
    o=run("_j.py")
    try: failed,total=json.loads(o.strip().splitlines()[-1])
    except Exception: failed,note=["did not run"],o[-200:]
elif task=="g2":
    tests_from_fixed("test_renderers.py")
    failed,total,note=pyt("tests","--deselect","tests/test_renderers.py::TestRSTRendererLineBreaks","-k","not raw_html_625 and not raw_html_626 and not nonempty_reference_destination_format and not rst_list_content and not html_safety and not escape_false_only")
elif task=="g3":
    tests_from_fixed("test_dos_prevention.py","test_utils.py"); 
    failed,total,note=pyt("tests")
    shutil.copy(HERE/"dos_judge.py",tmp/"_d.py"); o=run("_d.py"); 
    for l in o.splitlines():
        if l.startswith("OK"): total+=1
        elif l.startswith("FAILED"): total+=1; failed.append(l[7:])
elif task=="g4":
    tests_from_fixed("test_split.py"); failed,total,note=pyt("tests")
elif task=="g6":
    tests_from_fixed("test_regressions.py"); failed,total,note=pyt("tests")
shutil.rmtree(tmp.parent,ignore_errors=True)
print(json.dumps({"task":task,"run":proj.name,"pass":not failed and total>0,"ok":total-len(failed),"total":total,"failed":failed[:400],"note":"" if total else note},ensure_ascii=False))
