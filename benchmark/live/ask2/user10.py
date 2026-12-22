"""user10.py: the simulated user. Answers the messages of every run until the file `stop` appears. Knows the maintainers' own change, answers only what is asked."""
import json,os,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
G=Path(__file__).resolve().parent; KEY=G.parent/"r11key"; T={x["t"]:x for x in json.loads((G/"tasks.json").read_text())}
P="""You are the maintainer of a Python project. You asked a developer for the change under REQUEST. OUTCOME is the change that you want in the end; the developer cannot see it.
The developer sends you MESSAGE before or while working. Reply as a busy person who knows what they want:
- Answer only what the message asks or states. Go through its examples and names: say which are wrong and what you expect instead, one short line each. Say "rest is fine" for the others.
- To an open question such as "what did I leave out?", name at most ONE thing, in a few words, the most important behaviour missing from the message.
- Speak about behaviour, public names, signatures and error types. Never paste code, never mention tests, files or this outcome.
- If the outcome does not settle a question, say "your call".
- At most 120 words.

REQUEST
{req}

OUTCOME
{diff}

MESSAGE
{msg}
"""
def key(t):
    f=KEY/f"{t}.diff"
    if not f.exists():
        import re
        a,b=G/"tasks"/t/"project",KEY/t/"fixed"; o=subprocess.run(["git","diff","--no-index","--no-color","-U4",a.as_posix(),b.as_posix()],capture_output=True,text=True,encoding="utf-8",errors="replace").stdout
        keep=[c for c in re.split(r"(?m)^(?=diff --git )",o) if re.match(r"diff --git \S+\.py\s",c) and not re.search(r"(^|/)tests?/|/test_|_test\.py|testing/",c.split("\n")[0].rsplit("/fixed/",1)[-1])]
        f.write_text("".join(keep)[:60000],encoding="utf-8")
    return f.read_text(encoding="utf-8")
def reply(q):
    run=q.parent.parent.name; t=run.split("-")[0]; msg=q.read_text(encoding="utf-8"); env={x:v for x,v in os.environ.items() if not x.upper().startswith(("CLAUDE","ANTHROPIC"))}
    r=subprocess.run(["claude","-p","--model","haiku","--output-format","json","--setting-sources","project","--strict-mcp-config","--tools","","--no-session-persistence","--system-prompt","You play a project maintainer who replies to a developer. Output only the reply."],
        cwd=KEY,env=env,input=P.format(req=(G/"req"/f"{t}.txt").read_text(encoding="utf-8"),diff=key(t),msg=msg),capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=170)
    try: o=json.loads(r.stdout); a=o["result"]
    except (ValueError,KeyError): a="Your call."; o={"result":"FAILED "+(r.stdout+r.stderr)[-300:]}
    with open(G/"asked.jsonl","a",encoding="utf-8") as f: f.write(json.dumps({"run":run,"msg":msg,"answer":o["result"],"cost":o.get("total_cost_usd")},ensure_ascii=False)+"\n")
    x=q.with_suffix(".w"); x.write_text(a,encoding="utf-8"); x.rename(q.with_suffix(".a"))
if __name__=="__main__":
    seen=set(); (G/"stop").unlink(missing_ok=True); KEY.mkdir(exist_ok=True)
    with ThreadPoolExecutor(6) as ex:
        while not (G/"stop").exists():
            for q in (G/"runs").glob("*/mail/*.q"):
                if q not in seen and not q.with_suffix(".a").exists(): seen.add(q); ex.submit(reply,q)
            time.sleep(.5)
