"""fake_claude.py <run>: stands in for Claude Code in a dry run. It costs nothing and thinks nothing: it writes to the user like the arm would, then leaves the
project as it is (none), copies the maintainers' source into it (short), or one of the two by a fixed draw (old, new). Its results mean nothing; they only drive every script from start to end."""
import json,shutil,subprocess,sys
from pathlib import Path
import mine12
from common import *
from user12 import draw
name=sys.argv[1]; t,arm,model,user=split(name); T=load()[t]; sys.stdin.read(); asked=""
if arm!="none": asked=subprocess.run([sys.executable,"../ask.py"],input="1. f('') -> ''\n2. f(None) -> TypeError\n3. f(1) -> ?\nWhich lines are wrong, and what did I leave out?",capture_output=True,text=True,encoding="utf-8").stdout; assert asked.strip()
if draw(name)<{"none":0,"short":1}.get(arm,.7):   # none never and short always: that checks the judge on every task
    for b in T["source"]: (Path.cwd()/b).parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(KEY/t/"fixed"/b,b)
c={"haiku":.02,"sonnet":.3}[model]*(1 if arm=="none" else 1.3)*(.8+.4*draw(name,"cost"))
print(json.dumps({"type":"result","subtype":"success","is_error":False,"result":"dry run","num_turns":9,"total_cost_usd":round(c,4),"usage":{"input_tokens":1,"cache_creation_input_tokens":1,"cache_read_input_tokens":1,"output_tokens":1}}))
