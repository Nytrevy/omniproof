"""act12.py run|sum : does Claude call the skill by itself? A run stops at the first Skill call or the first edit.
Variants: desc (the skill is installed, nothing else) | hook (one line at session start, as the plugin does) | claudemd | agentsmd (the same line in that file; Claude Code reads
AGENTS.md only where there is no CLAUDE.md, so the project's own files are taken out in every variant). 12 real requests (3 per stratum) and the 12 trivial ones of trivial.json.
With --dry-run a stand-in answers and nothing is paid.
R12_ACT=<folder>: where the runs go. Claude Code reads a project's CLAUDE.md only in a folder that you have trusted, so `run` first asks it whether the line arrives.
R12_VARIANTS=claudemd,hook: only these."""
import collections,json,os,shutil,subprocess,sys,threading
from concurrent.futures import ThreadPoolExecutor
import projects as P
from common import *
D=Path(os.environ.get("R12_ACT") or RUNS/"act"); T=load(); VARIANTS=("desc","hook","claudemd","agentsmd")
def arrives():
    """Does Claude Code load a CLAUDE.md in the folder of the runs? (paid, about a cent)"""
    d=D/"check"; d.mkdir(parents=True,exist_ok=True); subprocess.run(["git","init","-q"],cwd=d); (d/"CLAUDE.md").write_text("The secret word of this project is TANGERINE.\n",encoding="utf-8")
    e={k:v for k,v in os.environ.items() if not k.upper().startswith(("CLAUDE","ANTHROPIC"))}
    o=subprocess.run(["claude","-p","--model",MODELS["haiku"],"--setting-sources","project","--strict-mcp-config","--tools","","--no-session-persistence"],cwd=d,env=e,input="What is the secret word of this project? Answer NONE if you were not told.",capture_output=True,text=True,encoding="utf-8",errors="replace")
    return "TANGERINE" in o.stdout
def cases():
    n=collections.Counter(); real=[]
    for t,x in reversed(T.items()):   # from the end of the list: tasks without oracle or Sonnet runs
        if n[x["stratum"]]<3: n[x["stratum"]]+=1; real.append((t,t,(G/"requests"/f"{t}.txt").read_text(encoding="utf-8")))
    return real+[(x["id"],next(t for t in T if T[t]["repo"]==x["repo"]),x["text"]) for x in json.loads((G/"trivial.json").read_text(encoding="utf-8"))]
def one(j):
    model,v,(i,t,txt)=j; name=f"{i}-{v}-{model}"; r=D/name
    if (r/"end.json").exists(): return
    d=r/"p"; r.mkdir(parents=True); P.start(T[t],d)
    s=d/".claude/skills/omniproof"; shutil.copytree(REPO/"skill/omniproof",s,ignore=shutil.ignore_patterns("__pycache__")); shutil.copyfile(G/"SKILL.frozen.md",s/"SKILL.md")
    if v in("claudemd","agentsmd"): (d/{"claudemd":"CLAUDE.md","agentsmd":"AGENTS.md"}[v]).write_text(LINE+"\n",encoding="utf-8")
    if v=="hook": (d/".claude/settings.json").write_text(json.dumps({"hooks":{"SessionStart":[{"hooks":[{"type":"command","command":f'echo "{LINE}"'}]}]}}),encoding="utf-8")
    subprocess.run(["git","init","-q"],cwd=d); P.link(T[t]["repo"],d)
    cmd=["claude","-p","--model",MODELS[model],"--output-format","stream-json","--verbose","--setting-sources","project","--strict-mcp-config","--permission-mode","acceptEdits","--allowedTools","Bash,PowerShell,Edit,Write,Read,Glob,Grep,Skill","--max-turns","25","--no-session-persistence"]
    if os.environ.get("R12_DRY"): cmd=[sys.executable,"-c","import json,sys;sys.stdin.read();print(json.dumps({'type':'assistant','message':{'content':[{'type':'tool_use','name':sys.argv[1],'input':{'skill':'omniproof'}}]}}))","Skill" if v!="desc" and i==t else "Edit"]
    p=subprocess.Popen(cmd,cwd=d,env=P.env(d,T[t]["repo"]),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding="utf-8",errors="replace")
    clock=threading.Timer(240,p.kill); clock.start(); p.stdin.write(txt); p.stdin.close(); out,n="end",0; use=collections.Counter()
    for l in p.stdout:
        try: e=json.loads(l)
        except ValueError: continue
        if e.get("type")=="result" and e.get("is_error"): out="ERROR "+str(e.get("result"))[:120]
        if e.get("type")!="assistant": continue
        use.update({k:x for k,x in (e["message"].get("usage") or {}).items() if isinstance(x,int)})
        for c in e["message"].get("content") or []:
            if isinstance(c,dict) and c.get("type")=="tool_use":
                n+=1
                if c["name"]=="Skill" and str(c["input"].get("skill")).endswith("omniproof"): out="skill"
                elif c["name"] in("Edit","Write","NotebookEdit"): out="edit"
                if out!="end": break
        if out!="end": break
    if not clock.is_alive() and out=="end": out="TIMEOUT"
    clock.cancel(); p.kill(); p.wait(); (r/"end.json").write_text(json.dumps({"case":i,"real":i==t,"variant":v,"model":model,"end":out,"tools":n,"usage":use}),encoding="utf-8")
if __name__=="__main__":
    if sys.argv[1]=="run":
        if not os.environ.get("R12_DRY") and os.environ.get("R12_PAID")!="yes": sys.exit("This starts paid runs. Set R12_PAID=yes, or pass --dry-run for a free rehearsal.")
        only=[v for v in VARIANTS if v in (os.environ.get("R12_VARIANTS") or ",".join(VARIANTS)).split(",")]
        if "claudemd" in only and not os.environ.get("R12_DRY") and not arrives(): sys.exit(f"Claude Code does not load CLAUDE.md in {D}: set R12_ACT to a folder inside one that you have trusted.")
        J=[(m,v,c) for m in(sys.argv[2:] or MODELS) for v in only for c in cases()]; print(len(J),"runs"); D.mkdir(parents=True,exist_ok=True)
        with ThreadPoolExecutor(6) as ex: list(ex.map(one,J))
    R=[json.loads(f.read_text(encoding="utf-8")) for f in D.glob("*/end.json")] or [json.loads(l) for l in (G/"activation.jsonl").read_text(encoding="utf-8").splitlines()]   # without runs of your own: the published ones
    for m in MODELS:
        for v in VARIANTS:
            x=[r for r in R if r["model"]==m and r["variant"]==v]
            if x: print(f"{m:7}{v:9}"," ".join(f"{k}: {sum(r['end']=='skill' for r in x if r['real']==b)} of {sum(r['real']==b for r in x)}" for k,b in(("real",True),("trivial",False))),"  errors",sum(r["end"][:5] in("ERROR","TIMEO") for r in x))
