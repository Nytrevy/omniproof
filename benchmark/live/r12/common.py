"""common.py: names, folders and texts of round 12. Two folders outside this repository: R12_WORK holds env/ (dependencies), tasks/ and runs/;
R12_KEY, which no text shown to an agent names, holds what gives the answer away: src/ (clones), built/ (names of the hidden tests) and the maintainers' versions."""
import json,os,sys
from pathlib import Path
if "--dry-run" in sys.argv: sys.argv.remove("--dry-run"); os.environ["R12_DRY"]="1"   # the same as R12_DRY=1: nothing is paid, results go to runs-dry/
G=Path(__file__).resolve().parent; REPO=G.parents[2]; W=Path(os.environ.get("R12_WORK") or G/"work"); KEY=Path(os.environ.get("R12_KEY") or W.parent/"r12key"); SRC=KEY/"src"; BUILT=KEY/"built"; RUNS=W/("runs-dry" if os.environ.get("R12_DRY") else "runs")
MODELS={"haiku":"claude-haiku-5-5","sonnet":"claude-sonnet-5-6"}; USER_MODEL="claude-haiku-5-5"
ARMS=("none","short","old","new"); SONNET_ARMS=("none","old") if (W/"scope").is_file() and (W/"scope").read_text().strip()=="cheap" else ARMS   # README, "Scope"
TEXT={"old":"SKILL.frozen.md","new":"SKILL.candidate.md"}
SHORT="Before you write code, send the maintainer the signatures you plan and up to 8 examples (call -> result) of what the request leaves open, and ask which are wrong and what is missing.\nDo not change or delete existing tests without asking the user first. If one contradicts the request, leave it and say so.\n"
SKILL="You have the OMNIPROOF skill. Before anything else, read .claude/skills/omniproof/SKILL.md and follow it in this task. The user is the maintainer.\n"
LINE="Before you write code for a request that adds or changes behaviour (feature, bug fix, validation), invoke the omniproof skill. Not for typos, renames, docs or questions."
def load(): return {x["t"]:x for x in json.loads((G/"tasks.json").read_text(encoding="utf-8"))}
def split(name): t,arm,model,user=name.split("-"); return t,arm,model,user
def plan():
    """The registered runs in their fixed order: (block, name). One block holds every arm of a few tasks, so a stop between blocks stays paired."""
    T=load(); L=list(T); out=[]
    def blocks(label,tasks,model,user,arms,size):
        for i in range(0,len(tasks),size): out.extend((f"{label}-{i//size+1:02}",f"{t}-{a}-{model}-{user}") for t in tasks[i:i+size] for a in arms)
    blocks("main",L,"haiku","real",ARMS,4); blocks("oracle",[t for t in L if T[t]["oracle"]],"haiku","oracle",ARMS[1:],4); blocks("sonnet",[t for t in L if T[t]["sonnet"]],"sonnet","real",SONNET_ARMS,4)
    return out
