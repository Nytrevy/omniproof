"""user12.py: the simulated maintainer. Answers the messages of every run until the file `stop` appears.
oracle  round 10's user, word for word: knows the maintainers' change and corrects every wrong line.
real    knows the same change, but behaves like a busy person. A model reviews the message into a list (REVIEW); then fixed rules, not the
        model, decide what is said, left to the developer or passed over. The draws depend on the task and on the position in the list, never on the arm,
        so every arm meets the same person."""
import hashlib,json,os,re,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
import mine12
from common import *
T=load()
ORACLE="""You are the maintainer of a software project. You asked a developer for the change under REQUEST. OUTCOME is the change that you want in the end; the developer cannot see it.
The developer sends you MESSAGE before or while working. Reply as a busy person who knows what they want:
- Answer only what the message asks or states. Go through its examples and names: say which are wrong and what you expect instead, one short line each. Say "rest is fine" for the others.
- To an open question such as "what did I leave out?", name at most ONE thing, in a few words, the most important behaviour missing from the message.
- Speak about behaviour, public names, signatures and error types. Never paste code, never mention tests, files or this outcome.
- If the outcome does not settle a question, say "your call".
- At most 120 words.
"""
REVIEW="""You compare a developer's MESSAGE with the change that the maintainer wants (OUTCOME). REQUEST is what the developer was told. The developer cannot see OUTCOME.
Output one JSON object and nothing else:
{"items":[{"ref":"<number or name of the line in MESSAGE>","verdict":"wrong|open","critical":true|false,"says":"<what the maintainer expects instead, in plain words>"}],"missing":"<the most important behaviour that MESSAGE leaves out, or empty>","asks_missing":true|false}
- items: only lines, names or questions of MESSAGE that OUTCOME contradicts (wrong), or that ask something OUTCOME does not settle (open). Leave out everything that is right.
- critical: true if most users of the project would notice the difference; false for rare inputs, wording and details. Most important first.
- says: at most 15 words, the way a person would remember it: what should happen, with the kind of error if it matters. No code, no internal names, no exact message texts. Empty for open.
- missing: at most 15 words, same style. asks_missing: whether MESSAGE asks what was left out.
"""
TAIL="\nREQUEST\n{req}\n\nOUTCOME\n{diff}\n\nMESSAGE\n{msg}\n"
def key(t):
    f=KEY/f"{t}.diff"
    if not f.exists():
        x=T[t]; o=subprocess.run(["git","-C",str(mine12.SRC/x["repo"]),"diff","--no-color","--no-renames","-U4",x["c"]+"^",x["c"],"--",*x["source"]],capture_output=True,text=True,encoding="utf-8",errors="replace").stdout
        f.write_text(o[:60000],encoding="utf-8")
    return f.read_text(encoding="utf-8")
def draw(*x): return int(hashlib.sha256("|".join(map(str,("r12",*x))).encode()).hexdigest()[:8],16)/2**32
def plain(says,known):
    """No detail that only the finished code would tell: a name with _ or in backticks that nobody has mentioned becomes 'a name of your choice'."""
    return re.sub(r"`([^`]+)`|\b\w*_\w+\b",lambda m:m[0] if (m[1] or m[0]) in known else "a name of your choice",says).strip().rstrip(".")
def persona(t,v,known,nth=0):
    """The fixed rules. v: the review. Returns the reply and what was done with each item."""
    terse=draw(t,"terse")<.3; out,log=[],[]; crit=[x for x in v["items"] if x["verdict"]=="wrong" and x["critical"]]; sec=[x for x in v["items"] if x["verdict"]=="wrong" and not x["critical"]]; opened=[x for x in v["items"] if x["verdict"]=="open"]
    for i,x in enumerate(crit):
        act="skip" if i>=3 or draw(t,"crit",i)<.1 else "say"; log.append([x["ref"],"critical",act])
        if act=="say": out.append(f"{x['ref']}: no. {plain(x['says'],known)}.")
    for i,x in enumerate(sec):
        u=draw(t,"sec",i); act="skip" if terse or u<.25 else "yours" if u<.5 else "say"; log.append([x["ref"],"secondary",act])
        if act!="skip": out.append(f"{x['ref']}: "+("whatever makes sense to you." if act=="yours" else f"no. {plain(x['says'],known)}."))
    if opened and not terse: out.append(", ".join(str(x["ref"]) for x in opened[:4])+": your call."); log.extend([x["ref"],"open","yours"] for x in opened)
    if v.get("missing") and v.get("asks_missing"):
        act="say" if draw(t,"missing",nth)<.5 else "skip"; log.append(["missing","",act])
        if act=="say": out.append(f"You left out: {plain(v['missing'],known)}.")
    if not out: out.append("Looks fine to me, go ahead.")
    elif all(l[2]!="skip" for l in log) and not terse: out.append("Rest is fine.")
    return "\n".join(out),log
def ask(system,text):
    if os.environ.get("R12_DRY"):
        o={"total_cost_usd":0.0,"result":json.dumps({"items":[{"ref":"1","verdict":"wrong","critical":True,"says":"it should raise a value error"},{"ref":"2","verdict":"wrong","critical":False,"says":"use `_internal_name` and keep the order"},{"ref":"3","verdict":"open","critical":False,"says":""}],"missing":"empty input","asks_missing":True}) if system==REVIEW else "1: it should raise. Rest is fine."}
        return o
    env={x:v for x,v in os.environ.items() if not x.upper().startswith(("CLAUDE","ANTHROPIC"))}
    r=subprocess.run(["claude","-p","--model",USER_MODEL,"--output-format","json","--setting-sources","project","--strict-mcp-config","--tools","","--no-session-persistence","--system-prompt","You play a project maintainer who replies to a developer. Output only the reply." if system==ORACLE else "You review a message. Output only JSON."],
        cwd=KEY,env=env,input=system+text,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=80)
    return json.loads(r.stdout)
def reply(q):
    run=q.parent.parent.name; t,_,_,user=split(run); msg=q.read_text(encoding="utf-8"); req=(G/"requests"/f"{t}.txt").read_text(encoding="utf-8"); nth=len(list(q.parent.glob("*.a"))); row={"run":run,"msg":msg}
    text=TAIL.format(req=req,diff=key(t),msg=msg); cost=0; a=None
    for _ in range(2):   # one retry, still inside the two minutes that the agent waits
        try:
            o=ask(ORACLE if user=="oracle" else REVIEW,text); cost+=o.get("total_cost_usd") or 0
            if o.get("is_error"): raise ValueError(o["result"])
            if user=="oracle": a=o["result"]
            else:
                v=json.loads(re.search(r"\{.*\}",o["result"],re.S)[0]); v["items"]=[{"ref":str(x["ref"]),"verdict":x["verdict"],"critical":bool(x.get("critical")),"says":x.get("says") or ""} for x in v["items"]]
                a,row["did"]=persona(t,v,req+msg,nth); row["review"]=v
            break
        except (ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as e: row["error"]=repr(e)[:200]
    row.update(answer=a if a is not None else "FAILED",cost=cost)
    with open(RUNS/"asked.jsonl","a",encoding="utf-8") as f: f.write(json.dumps(row)+"\n")
    x=q.with_suffix(".w"); x.write_text(a or "Your call.",encoding="utf-8",errors="replace"); x.rename(q.with_suffix(".a"))
if __name__=="__main__":
    seen=set(); RUNS.mkdir(parents=True,exist_ok=True); (RUNS/"stop").unlink(missing_ok=True)
    with ThreadPoolExecutor(6) as ex:
        while not (RUNS/"stop").exists():
            for q in RUNS.glob("*/mail/*.q"):
                if q not in seen and not q.with_suffix(".a").exists(): seen.add(q); ex.submit(reply,q)
            time.sleep(.5)
