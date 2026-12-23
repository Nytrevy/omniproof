"""spend12.py <budget> : prints the spending and fails when it reaches the budget. spend12.py void <run>.. : sets aside the runs that failed
for a reason outside the agent (quota, network, simulated user), and prints why. A timeout of the agent counts as its result."""
import json,sys,time
from common import *
def out(n):
    try: return json.loads((RUNS/n/"out.json").read_text(encoding="utf-8"))
    except (OSError,ValueError): return None
if sys.argv[1]=="void":
    asked=[json.loads(l) for l in (RUNS/"asked.jsonl").read_text(encoding="utf-8").splitlines()] if (RUNS/"asked.jsonl").exists() else []
    mail={q.parent.parent.name for q in RUNS.glob("*/mail/*.q")}; lost={r["run"] for r in asked if r["answer"]=="FAILED"}&mail; why=[]
    for n in sys.argv[2:]:
        o=out(n)
        if o is None: why.append(f"void {n}: no result")
        elif o.get("is_error") and o.get("result")!="TIMEOUT" and o.get("subtype")!="error_max_turns": why.append(f"void {n}: {str(o.get('result'))[:120]}")
        elif n in lost: why.append(f"void {n}: the user could not answer")
    if why:
        (W/"void").mkdir(exist_ok=True); stamp=int(time.time()); hit={w.split()[1].rstrip(":") for w in why}
        for n in hit:
            if (RUNS/n).exists(): (RUNS/n).rename(W/"void"/f"{n}-{stamp}")
        keep=[r for r in asked if r["run"] not in hit]; (RUNS/"asked.jsonl").write_text("".join(json.dumps(r)+"\n" for r in keep),encoding="utf-8"); print("\n".join(why))
else:
    s=sum(json.loads(f.read_text(encoding="utf-8")).get("total_cost_usd") or (.6 if "-sonnet-" in f.parent.name else .05)*("TIMEOUT" in f.read_text(encoding="utf-8")) for d in(RUNS,W/"void") for f in d.glob("*/out.json")); s+=sum(json.loads(l).get("cost") or 0 for l in (RUNS/"asked.jsonl").read_text(encoding="utf-8").splitlines()) if (RUNS/"asked.jsonl").exists() else 0
    print(f"spent ${s:.2f} of ${sys.argv[1]}"); sys.exit(s>=float(sys.argv[1]))
