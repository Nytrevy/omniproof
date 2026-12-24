"""projects.py: how each project of round 12 is tested. One place, used by the builder and by the judge.
tests(repo, folder, files) -> (names that pass, {name that fails: message}). Names are `file::title`."""
import io,json,os,re,shutil,subprocess,sys,tarfile,tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from common import SRC,W
ENV=W/"env"; PY=os.environ.get("LIVE_PYTHON",sys.executable)
JS={"hono":"vitest","h3":"vitest","axios":"vitest","immer":"vitest","zod":"vitest","fast-check":"vitest","es-toolkit":"vitest","clack":"vitest","keyv":"vitest","xstate":"vitest","jotai":"vitest",
    "fastify":"node","koa":"node","ws":"mocha","qs":"tape"}
PACKAGES={"clack","fast-check"}  # vitest is configured in the package, not at the root
LIMIT=int(os.environ.get("R12_TEST_LIMIT","200")); IGN=shutil.ignore_patterns("node_modules","__pycache__",".pytest_cache",".git",".omniproof",".claude")
def howto(repo):
    """The line that tells every agent how to run the tests here."""
    return {"vitest":"`npx vitest run <file>`"+(" inside the package's folder" if repo in PACKAGES else ""),"node":"`node --test <file>`","mocha":"`npx mocha <file>`","tape":"`npx tape <file>`"}.get(JS.get(repo),"`python -m pytest <file>`")
def lang(repo): return "js" if repo in JS else "py"
def _join(src,dst):
    if os.name=="nt": import _winapi; _winapi.CreateJunction(str(src),str(dst))
    else: dst.symlink_to(src,target_is_directory=True)
def archive(repo,commit,d):
    """A project as it is in that commit, straight from git: nothing that an earlier test run wrote (reports, caches, screenshots named after hidden tests) can come along."""
    d=Path(d); d.mkdir(parents=True); o=subprocess.run(["git","-C",str(SRC/repo),"archive",commit],capture_output=True,check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(o)) as t:
        for m in t.getmembers():
            if m.isfile() or m.isdir(): t.extract(m,d,filter="data")
AGENT_FILES={".claude","CLAUDE.md","AGENTS.md","GEMINI.md",".cursorrules"}
def start(task,d):
    """The project before the change, without instructions to agents: every arm gets the same ones from us."""
    archive(task["repo"],task["c"]+"^",d)
    for f in [f for f in Path(d).rglob("*") if f.name in AGENT_FILES]: shutil.rmtree(f) if f.is_dir() else f.unlink(missing_ok=True)
def link(repo,d):
    """Give a run folder what the shared environment has: links to the installed dependencies, so it stays small. A workspace package
    is linked to the run's own copy, never to another version. Version files that a build would write are copied."""
    d=Path(d); e=ENV/repo
    for f in (e/"generated").rglob("*.py") if (e/"generated").is_dir() else []:
        t=(d/"src" if (d/"src").is_dir() else d)/f.relative_to(e/"generated")
        if t.parent.is_dir() and not t.exists(): shutil.copy(f,t)
    if repo not in JS: return
    root=Path(os.path.realpath(e))
    for nm in [x for p in("node_modules","*/node_modules","*/*/node_modules","*/*/*/node_modules") for x in e.glob(p) if "node_modules" not in x.relative_to(e).parts[:-1]]:
        t=d/nm.relative_to(e)
        if t.exists() or not t.parent.is_dir(): continue
        if not (e/"node_modules/.pnpm").is_dir(): _join(nm,t); continue
        t.mkdir()
        for x in [c for c in nm.iterdir() if c.name[0]!="@"]+[c for s in nm.glob("@*") for c in s.iterdir()]:
            y=t/x.relative_to(nm); q=Path(os.path.realpath(x)); y.parent.mkdir(exist_ok=True)
            if x.is_file(): shutil.copy(x,y); continue
            rel=q.relative_to(root) if q.is_relative_to(root) else None
            own=d/rel if rel and "node_modules" not in rel.parts else q
            if own.is_dir(): _join(own,y)
def env(d,repo):
    e={k:v for k,v in os.environ.items() if not k.upper().startswith(("CLAUDE","ANTHROPIC","OMNIPROOF","R12_","LIVE_"))}
    e.update(PYTHONDONTWRITEBYTECODE="1",PYTHONUTF8="1",CI="1",NO_COLOR="1",TZ="UTC",NODE_NO_WARNINGS="1")
    if lang(repo)=="py": e["PYTHONPATH"]=str(d/"src" if (d/"src").is_dir() else d)
    else: e["NODE_OPTIONS"]='--require "'+(Path(__file__).resolve().parent/"noopen.cjs").as_posix()+'"'
    return e
def unlink(d):
    """Remove the links before a folder is deleted, so that nothing can follow them into the shared environment."""
    for a,dirs,_ in os.walk(d,followlinks=False):
        for x in list(dirs):
            p=os.path.join(a,x)
            if os.path.islink(p) or (hasattr(os.path,"isjunction") and os.path.isjunction(p)): dirs.remove(x); (os.rmdir if os.name=="nt" else os.unlink)(p)
def py(repo):
    v=ENV/repo/"venv"/("Scripts/python.exe" if os.name=="nt" else "bin/python"); return str(v) if (ENV/repo/".ok").exists() and v.exists() else PY
def sh(cmd,d,repo):
    p=subprocess.Popen(cmd,cwd=d,env=env(Path(d),repo),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,text=True,encoding="utf-8",errors="replace")
    try: return p.communicate(timeout=LIMIT)[0]
    except subprocess.TimeoutExpired:
        if os.name=="nt": subprocess.run(["taskkill","/F","/T","/PID",str(p.pid)],capture_output=True)   # our own child and what it started
        p.kill(); p.communicate(); return None
def tests(repo,d,files):
    d=Path(d); files=[f for f in files if (d/f).exists()]; ok,bad=set(),{}
    if not files: return ok,bad
    kind=JS.get(repo,"pytest"); T={"TIMEOUT":""}
    def add(f,name,passed,msg=""):
        n=f"{f}::{name.strip()}"
        if passed and n not in bad: ok.add(n)
        elif not passed: ok.discard(n); bad[n]=re.sub(r"\x1b\[[0-9;]*m","",str(msg)).strip()[:140]
    if kind=="pytest":
        o=sh([py(repo),"-m","pytest",*files,"-q","--tb=line","-rA","-p","no:cacheprovider","-p","no:randomly","-W","ignore::pytest.PytestConfigWarning","-o","addopts="],d,repo)
        if o is None: return set(),T
        for l in o.splitlines():
            if l.startswith("PASSED "): ok.add(l[7:])
            elif l.startswith(("FAILED ","ERROR ")): n,_,m=l.split(" ",1)[1].partition(" - "); bad[n]=m[:140]
        return ok-set(bad),bad
    with tempfile.TemporaryDirectory() as tmp:
        out=Path(tmp)/"o"
        if kind=="vitest":
            groups={}
            for f in files:
                p=re.match(r"(packages/[^/]+)/(.*)",f) if repo in PACKAGES else None; groups.setdefault(p[1] if p else ".",[]).append(p[2] if p else f)
            for g,fs in groups.items():
                bin=next((b for b in (d/g/"node_modules/vitest/vitest.mjs",d/"node_modules/vitest/vitest.mjs",ENV/repo/"node_modules/.pnpm/node_modules/vitest/vitest.mjs") if b.exists()),None)
                if not bin: return set(),{"NO VITEST":""}
                r=Path(tmp)/f"r{len(g)}.json"; o=sh(["node",str(bin),"run",*fs,"--reporter=json",f"--outputFile={r}","--coverage.enabled=false","--typecheck.enabled=false"],d/g,repo)
                if o is None: return set(),T
                if not r.exists(): bad[f"{g}::NO REPORT"]=o[-300:]; continue
                for s in json.loads(r.read_text(encoding="utf-8"))["testResults"]:
                    f=os.path.relpath(s["name"],os.path.realpath(d)).replace("\\","/")
                    if not s["assertionResults"]: add(f,"(file)",s["status"]=="passed",s.get("message",""))
                    for a in s["assertionResults"]:
                        if a["status"] in("passed","failed"): add(f,a["fullName"],a["status"]=="passed",(a.get("failureMessages") or [""])[0])
        elif kind=="node":
            for f in files:
                o=sh(["node","--test","--test-reporter=junit",f"--test-reporter-destination={out}",f],d,repo)
                if o is None: return set(),T
                def walk(e,p=""):
                    for c in e:
                        if c.tag=="testsuite": walk(c,p+c.get("name","")+" > ")
                        elif c.tag=="testcase" and c.find("skipped") is None: x=c.find("failure"); add(f,p+c.get("name",""),x is None,"" if x is None else x.get("message") or "")
                try: walk(ET.parse(out).getroot())
                except (ET.ParseError,OSError): bad[f+"::NO REPORT"]=(o or "")[-200:]
        elif kind=="mocha":
            for f in files:
                o=sh(["node",str(next(x for x in(d/"node_modules/mocha/bin/mocha.js",d/"node_modules/mocha/bin/mocha") if x.exists())),"--reporter","json","--reporter-option",f"output={out}","--exit",f],d,repo)
                if o is None: return set(),T
                try: j=json.loads(out.read_text(encoding="utf-8")); out.unlink()
                except (OSError,ValueError): bad[f+"::NO REPORT"]=o[-200:]; continue
                for a in j["passes"]: add(f,a["fullTitle"],True)
                for a in j["failures"]: add(f,a["fullTitle"],False,a.get("err",{}).get("message",""))
        elif kind=="tape":
            for f in files:
                o=sh(["node","node_modules/tape/bin/tape",f],d,repo)
                if o is None: return set(),T
                name="";
                for l in o.splitlines():
                    if l.startswith("# ") and not re.match(r"# (tests|pass|fail|ok)\b",l): name=l[2:]
                    elif m:=re.match(r"(not )?ok \d+ ?(.*)",l): add(f,name,not m[1],m[2])
    return ok-set(bad),bad
if __name__=="__main__":
    a,b=tests(sys.argv[1],Path(sys.argv[2]).resolve(),sys.argv[3:]); print(len(a),"pass",len(b),"fail",list(a)[:2],list(b.items())[:3])
