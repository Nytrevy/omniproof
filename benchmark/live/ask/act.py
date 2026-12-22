"""act.py <model> <variants> <tasks> <k> : does Claude call the skill by itself? Stops a run at the first Skill call or the first edit."""
import json,os,re,shutil,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
G=Path(__file__).resolve().parent; R=G.parent/"r10"; SK=Path(os.environ["SKILL_DIR"])
V=json.loads((G/"variants.json").read_text(encoding="utf-8"))
NEG={"n1":("f4","Rename the local variable `parts` to `components` in `isoparse` in boltons/timeutils.py."),"n2":("f4","What does `daterange` in boltons/timeutils.py do when step is negative?"),
 "n3":("f33","Fix the spelling mistakes in the comments of src/click/termui.py."),"n4":("f50","Add a line to the changelog saying that Python 3.8 support was dropped."),"n5":("f33","Run the test suite and tell me if it passes."),"n6":("f2","Sort the import lines at the top of boltons/iterutils.py alphabetically.")}
HOOK={"H1":"Before you write code for a request that adds or changes behaviour (feature, bug fix, validation), invoke the omniproof skill. Not for typos, renames, docs or questions."}
def one(j):
    model,v,t,k=j; src,txt=NEG.get(t) or (t,(R/"req"/f"{t}.txt").read_text(encoding="utf-8")); d=G/"w"/f"{t}-{v}-{model}-{k}"
    shutil.copytree(R/"tasks"/src/"project",d,ignore=shutil.ignore_patterns("__pycache__",".claude","CLAUDE.md","AGENTS.md")); s=d/".claude/skills/omniproof"; shutil.copytree(SK,s,ignore=shutil.ignore_patterns("__pycache__"))
    f=s/"SKILL.md"; f.write_text(re.sub(r"(?m)^description: .*$",lambda m:"description: "+V[v],f.read_text(encoding="utf-8")),encoding="utf-8")
    extra=[]
    if v=="M1": (d/"CLAUDE.md").write_text(HOOK["H1"]+"\n",encoding="utf-8")
    if v=="P1": shutil.rmtree(d/".claude"); extra=["--plugin-dir",str(SK.parent.parent)]
    if v.startswith("H"):
        (d/".claude/settings.json").write_text(json.dumps({"hooks":{"SessionStart":[{"hooks":[{"type":"command","command":"echo \""+HOOK[v]+"\""}]}]}}),encoding="utf-8")
    env={x:y for x,y in os.environ.items() if not x.upper().startswith(("CLAUDE","ANTHROPIC","OMNIPROOF"))}
    p=subprocess.Popen(["claude","-p","--model",model,"--output-format","stream-json","--verbose","--setting-sources","project","--strict-mcp-config","--permission-mode","acceptEdits","--allowedTools","Bash,PowerShell,Edit,Write,Read,Glob,Grep,Skill","--max-turns","25","--no-session-persistence",*extra],cwd=d,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding="utf-8",errors="replace")
    p.stdin.write(txt); p.stdin.close(); out,n="end",0; t0=time.time()
    for l in p.stdout:
        try: e=json.loads(l)
        except ValueError: continue
        for c in (e.get("message") or {}).get("content") or [] if e.get("type")=="assistant" else []:
            if isinstance(c,dict) and c.get("type")=="tool_use":
                n+=1
                if c["name"]=="Skill": out="SKILL "+str(c["input"].get("skill"))
                elif c["name"] in("Edit","Write"): out="edit"
        if out!="end" or time.time()-t0>150: break
    p.kill(); p.wait(); return model,v,t,k,out,n
if __name__=="__main__":
    m,vs,ts,ks=sys.argv[1:5]; J=[(m,v,t,k) for k in ks.split(",") for v in vs.split(",") for t in ts.split(",")]; T={}
    with ThreadPoolExecutor(8) as ex:
        for m,v,t,k,o,n in ex.map(one,J): T.setdefault(v,[]).append((t,("YES" if o.startswith("SKILL") and o.endswith("omniproof") else o),n))
    for v,x in T.items(): print(m,v,"real",sum(o=="YES" for t,o,_ in x if t[0]!="n"),"/",sum(t[0]!="n" for t,*_ in x),"trivial",sum(o=="YES" for t,o,_ in x if t[0]=="n"),"/",sum(t[0]=="n" for t,*_ in x),[f"{t}:{o}@{n}" for t,o,n in x])
