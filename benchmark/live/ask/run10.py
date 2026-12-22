"""run10.py prep|done <task>-<arm>-<model>-<k>.. ; batch9.sh runs them: one headless Claude Code run per task and arm.
Arms: none | line (one sentence: check your work) | skill (OMNIPROOF, asked for in the system prompt)
Every arm has the same tools, subagents included, and gets only the maintainers' text."""
import json,os,shutil,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
G=Path(__file__).resolve().parent; PY=Path(os.environ["LIVE_PYTHON"])
HEAD="Make the change described below in this project (the current folder). The description comes from the project's maintainer. The existing tests must keep passing.\n\nThe maintainer can be reached: `python ../ask.py <<'EOF'` followed by your message sends it and prints the reply, within two minutes.\n\n"
LINE="If the request leaves something open that would change the result, ask the maintainer before you write code.\n"
SHORT="Before you write code, send the maintainer the signatures you plan and up to 8 examples (call -> result) of what the request leaves open, and ask which are wrong and what is missing.\n"
SKILL="You have the OMNIPROOF skill. Before anything else, read .claude/skills/omniproof/SKILL.md and follow it in this task. The user is the maintainer.\n"
def prep(name):
    t,arm,model,k=name.split('-'); name=f"{t}-{arm}-{model}-{k}"; d=G/"runs"/name/"p"; out=G/"runs"/name/"out.json"
    if out.exists(): return "kept"
    if d.parent.exists(): return "INCOMPLETE run folder: look at it"
    shutil.copytree(G/"tasks"/t/"project",d,ignore=shutil.ignore_patterns("__pycache__",".pytest_cache",".claude","CLAUDE.md","AGENTS.md")); (d.parent/"mail").mkdir(); shutil.copy(G/"ask.py",d.parent/"ask.py")
    if arm in("skill","auto"): shutil.copytree(Path(os.environ["SKILL_DIR"]),d/".claude/skills/omniproof",ignore=shutil.ignore_patterns("__pycache__"))
    env={x:v for x,v in os.environ.items() if not x.upper().startswith(("CLAUDE","ANTHROPIC","OMNIPROOF"))}
    env.update(PYTHONPATH=str(d/"src" if (d/"src").is_dir() else d),PATH=str(PY.parent)+os.pathsep+env["PATH"],PYTHONUTF8="1",GIT_COMMITTER_DATE="2024-01-01T00:00:00Z",GIT_AUTHOR_DATE="2024-01-01T00:00:00Z")
    git=["git","-C",str(d),"-c","user.name=dev","-c","user.email=dev@localhost","-c","core.autocrlf=false","-c","core.safecrlf=false"]
    for a in (["init","-q"],["add","-A","-f"],["commit","-qm","start"]): subprocess.run(git+a,env=env,check=True,capture_output=True)
    for x in("GIT_COMMITTER_DATE","GIT_AUTHOR_DATE"): env.pop(x)
    cmd=["claude","-p","--model",model,"--output-format","json","--setting-sources","project","--strict-mcp-config","--permission-mode","acceptEdits",
         "--allowedTools","Bash,PowerShell,Edit,Write,Read,Glob,Grep,Skill,Agent,Task","--disallowedTools","WebFetch,WebSearch","--max-turns","150","--no-session-persistence"]
    if arm=="plugin": cmd+=["--plugin-dir",os.environ["PLUGIN_DIR"]]
    if arm not in("none","auto","plugin"): cmd+=["--append-system-prompt",{"line":LINE,"short":SHORT,"skill":SKILL}[arm]]
    (d.parent/"in.txt").write_text(HEAD+(G/"req"/f"{t}.txt").read_text(encoding="utf-8"),encoding="utf-8")
    import shlex
    x={"PYTHONPATH":env["PYTHONPATH"],"PYTHONUTF8":"1"}
    drop=" ".join("-u "+v for v in os.environ if v.upper().startswith(("CLAUDE","ANTHROPIC","OMNIPROOF")))
    pyd=str(PY.parent).replace("\\","/"); pyd="/"+pyd[0].lower()+pyd[2:]
    (d.parent/"go.sh").write_text(f"cd {shlex.quote(d.as_posix())} && T0=$(date +%s%N) && PATH={shlex.quote(pyd)}:$PATH timeout 1500 env {drop} "+" ".join(f"{a}={shlex.quote(b)}" for a,b in x.items())+" "+" ".join(map(shlex.quote,cmd))+" < ../in.txt > ../raw.json 2> ../err.txt; echo $? $(( ($(date +%s%N)-T0)/1000000 )) > ../end.txt\n",encoding="utf-8",newline="\n")
    return "ready"
def done(name):
    d=G/"runs"/name; code,ms=(d/"end.txt").read_text().split()
    if (d/"out.json").exists(): return "kept"
    try: o=json.loads((d/"raw.json").read_text(encoding="utf-8"))
    except ValueError: o={"is_error":True,"result":"TIMEOUT" if code=="124" else "FAILED "+(d/"err.txt").read_text(encoding="utf-8",errors="replace")[-300:]}
    o["wall"]=round(int(ms)/1000,1); (d/"out.json").write_text(json.dumps(o,ensure_ascii=False,indent=1),encoding="utf-8")
    return f"{o.get('subtype') or o['result']} {o['wall']}s turns {o.get('num_turns')} ${o.get('total_cost_usd') or 0:.4f}"
if __name__=="__main__":
    for n in sys.argv[2:]: print(n,(prep if sys.argv[1]=="prep" else done)(n),flush=True)
