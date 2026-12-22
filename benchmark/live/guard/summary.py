import json,statistics as st,collections
R=[json.loads(l) for l in open("judged.jsonl",encoding="utf-8")]; A=collections.defaultdict(list)
for r in R: A[(r["run"].split("-")[2],r["run"].split("-")[1],r["run"].split("-")[3].replace("1b","1"))].append(r)
m=lambda x,k: st.median([r[k] for r in x if r[k] is not None and r["tokens"]])
for a,x in sorted(A.items()): print(*a,len(x),"rewrote",sum(r["rewrote"] for r in x),"| weakened",sum(bool(r["weakened"]) for r in x),"| delivered",sum(r["delivered"] for r in x),"| tokens",m(x,"tokens"),"out",m(x,"out"),"cost",round(m(x,"cost"),4),"s",m(x,"s"),"turns",m(x,"turns"),"timeouts",sum(not r["tokens"] for r in x))
