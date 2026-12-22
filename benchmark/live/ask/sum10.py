import json,sys,collections,statistics as st
R=[json.loads(l) for l in open("judged10.jsonl",encoding="utf-8")]; want=set(sys.argv[1].split(","))
A=collections.defaultdict(dict)
for r in R:
    t,a,m,k=r["run"].split("-")
    if t in want: A[(a,k)][t]=r
for (a,k),x in sorted(A.items()):
    v=list(x.values()); f=[1-r["hidden_ok"]/r["hidden"] for r in v]
    print(f"{a:6}{k:6} n={len(v)} right {sum(r['right'] for r in v)} fail {sum(r['hidden']-r['hidden_ok'] for r in v)}/{sum(r['hidden'] for r in v)} mean share {st.mean(f):.3f} broke {sum(r['broke'] for r in v)} cost med {st.median(r['cost'] or 0 for r in v):.4f} sum {sum(r['cost'] or 0 for r in v):.3f} s med {st.median(r['s'] for r in v)}", " ".join(f"{t}:{r['hidden']-r['hidden_ok']}" for t,r in sorted(x.items(),key=lambda q:int(q[0][1:]))))

if len(sys.argv)>2:
    import random
    k=sys.argv[2]
    def test(a,b):
        X,Y=A[(a,k)],A[(b,k)]; f=lambda r:1-r["hidden_ok"]/r["hidden"]; d=[f(X[t])-f(Y[t]) for t in X if t in Y]; nz=[x for x in d if x]; o=abs(sum(d))-1e-12; g=random.Random(1); N=200000
        p=(1+sum(abs(sum(x if g.random()<.5 else -x for x in nz))>=o for _ in range(N)))/(N+1)
        print(f"{a} vs {b}: n={len(d)} mean diff {st.mean(d):+.3f} better {sum(x<0 for x in d)} worse {sum(x>0 for x in d)} p={p:.4f}")
    for a,b in (("skill","none"),("skill","line"),("skill","short"),("short","none"),("line","none")): test(a,b)
