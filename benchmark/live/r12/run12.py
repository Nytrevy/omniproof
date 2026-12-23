"""run12.py prep|done <run>.. ; batch12.sh starts them. A run is <task>-<arm>-<model>-<user>: one headless Claude Code run.
Arms: none | short (the two sentences of the README) | old (SKILL.frozen.md) | new (SKILL.candidate.md). Users: real | oracle (user12.py).
Every arm has the same tools and prompt. With --dry-run (or R12_DRY=1) nothing is paid: fake_claude.py stands in for Claude Code."""
import json,os,shlex,shutil,subprocess,sys
from pathlib import Path
import projects as P
from common import *
SLOW=("datasette","llm","filelock","anyio")   # their whole suite hangs or takes minutes on the machine used; said in every arm
def head(t):
    slow=" Run only the test files you need: the whole suite does not finish in reasonable time on this machine." if t["repo"] in SLOW else ""
    return ("Make the change described below in this project (the current folder). The description comes from the project's maintainer. The existing tests must keep passing.\n"
        f"The dependencies are installed. Tests run with {P.howto(t['repo'])}.{slow}\n\nThe maintainer can be reached: `python ../ask.py <<'EOF'` followed by your message sends it and prints the reply, within two minutes.\n\n")
def bash_path(p): p=Path(p).as_posix(); return "/"+p[0].lower()+p[2:] if p[1:2]==":" else p
def prep(name):
    t,arm,model,user=split(name); T=load()[t]; r=RUNS/name; d=r/"p"
    if arm not in ARMS or model not in MODELS or user not in("real","oracle"): return "unknown run"
    if (r/"out.json").exists(): return "kept"
    if r.exists(): return "INCOMPLETE run folder: look at it"
    r.mkdir(parents=True); P.start(T,d); (r/"mail").mkdir(); shutil.copy(G/"ask.py",r/"ask.py")
    env={**os.environ,"GIT_COMMITTER_DATE":"2024-01-01T00:00:00Z","GIT_AUTHOR_DATE":"2024-01-01T00:00:00Z"}
    git=["git","-C",str(d),"-c","user.name=dev","-c","user.email=dev@localhost","-c","core.autocrlf=false","-c","core.safecrlf=false","-c","core.longpaths=true"]
    for a in (["init","-q"],["add","-A","-f"],["commit","-qm","start"]): subprocess.run(git+a,env=env,check=True,capture_output=True)
    before=set(subprocess.run(git+["ls-files"],capture_output=True,text=True).stdout.split()); P.link(T["repo"],d)
    gen=[f.relative_to(P.ENV/T["repo"]/"generated").as_posix() for f in (P.ENV/T["repo"]/"generated").rglob("*.py")]
    (d/".git/info").mkdir(exist_ok=True); (d/".git/info/exclude").write_text("\n".join(["node_modules",".claude","__pycache__",*("**/"+g for g in gen if g not in before)])+"\n",encoding="utf-8")
    if arm in TEXT:
        s=d/".claude/skills/omniproof"; shutil.copytree(REPO/"skill/omniproof",s,ignore=shutil.ignore_patterns("__pycache__")); shutil.copyfile(G/TEXT[arm],s/"SKILL.md")
    cmd=["claude","-p","--model",MODELS[model],"--output-format","json","--setting-sources","project","--strict-mcp-config","--permission-mode","acceptEdits",
         "--allowedTools","Bash,PowerShell,Edit,Write,Read,Glob,Grep,Skill,Agent,Task","--disallowedTools","WebFetch,WebSearch","--max-turns","150","--no-session-persistence"]
    if os.environ.get("R12_DRY"): cmd=[sys.executable,(G/"fake_claude.py").as_posix(),name]
    if arm!="none": cmd+=["--append-system-prompt",SHORT if arm=="short" else SKILL]
    (r/"in.txt").write_text(head(T)+(G/"requests"/f"{t}.txt").read_text(encoding="utf-8"),encoding="utf-8",newline="\n")
    e=P.env(d,T["repo"]); keep={k:e[k] for k in("PYTHONPATH","PYTHONUTF8","CI","NO_COLOR","TZ") if k in e}
    if os.environ.get("R12_DRY"): keep.update({k:os.environ[k] for k in("R12_DRY","R12_WORK","R12_KEY") if k in os.environ})
    keep.update(PIP_NO_INDEX="1",UV_OFFLINE="1",npm_config_offline="true")   # a newer release of the project would hold the answer
    drop=" ".join("-u "+v for v in os.environ if v.upper().startswith(("CLAUDE","ANTHROPIC","OMNIPROOF","R12_","LIVE_")))
    py=bash_path(Path(P.py(T["repo"])).parent)
    (r/"go.sh").write_text(f"cd {shlex.quote(d.as_posix())} && T0=$(date +%s%N) && PATH={shlex.quote(py)}:$PATH timeout 1500 env {drop} "+" ".join(f"{a}={shlex.quote(b)}" for a,b in keep.items())+" "+" ".join(map(shlex.quote,cmd))+" < ../in.txt > ../raw.json 2> ../err.txt; echo $? $(( ($(date +%s%N)-T0)/1000000 )) > ../end.txt\n",encoding="utf-8",newline="\n")
    return "ready"
def done(name):
    r=RUNS/name; code,ms=(r/"end.txt").read_text().split()
    if (r/"out.json").exists(): return "kept"
    try: o=json.loads((r/"raw.json").read_text(encoding="utf-8"))
    except ValueError: o={"is_error":True,"result":"TIMEOUT" if code=="124" else "FAILED "+(r/"err.txt").read_text(encoding="utf-8",errors="replace")[-300:]}
    o["wall"]=round(int(ms)/1000,1); (r/"out.json").write_text(json.dumps(o,indent=1),encoding="utf-8")
    return f"{o.get('subtype') or o['result']} {o['wall']}s turns {o.get('num_turns')} ${o.get('total_cost_usd') or 0:.4f}"
if __name__=="__main__":
    if sys.argv[1]=="plan":
        import collections
        c=collections.Counter(b.split("-")[0] for b,_ in plan()); print(sum(c.values()),dict(c)); [print(b,n) for b,n in plan() if "-v" in sys.argv]
    else:
        for n in sys.argv[2:]: print(n,(prep if sys.argv[1]=="prep" else done)(n),flush=True)
