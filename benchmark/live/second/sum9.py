import json,sys,collections,statistics as st
R=[json.loads(l) for l in open("judged9.jsonl",encoding="utf-8")]; want=set(sys.argv[1].split(","))
A=collections.defaultdict(dict)
for r in R:
    t,a,m,k=r["run"].split("-")
    if t in want: A[(a,k)][t]=r
for (a,k),x in sorted(A.items()):
    v=list(x.values()); f=[1-r["hidden_ok"]/r["hidden"] for r in v]
    print(f"{a:6}{k:6} n={len(v)} right {sum(r['right'] for r in v)} fail {sum(r['hidden']-r['hidden_ok'] for r in v)}/{sum(r['hidden'] for r in v)} mean share {st.mean(f):.3f} broke {sum(r['broke'] for r in v)} cost med {st.median(r['cost'] or 0 for r in v):.4f} sum {sum(r['cost'] or 0 for r in v):.3f} s med {st.median(r['s'] for r in v)}", " ".join(f"{t}:{r['hidden']-r['hidden_ok']}" for t,r in sorted(x.items(),key=lambda q:int(q[0][1:]))))
