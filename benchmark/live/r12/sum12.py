"""sum12.py [--allowed run,run]: the registered comparison and the decision rules. --allowed: runs whose weakened test the user had agreed to (read by hand, arm hidden)."""
import collections,json,random,statistics as st,sys
from common import *
OWN=(RUNS/"judged.jsonl").exists()   # without runs of your own: the published ones
R=[json.loads(l) for l in ((RUNS if OWN else G)/"judged.jsonl").read_text(encoding="utf-8").splitlines()]; T=load(); SONNET_ARMS=SONNET_ARMS if OWN else ("none","old")
ALLOWED=set(sys.argv[2].split(",")) if sys.argv[1:2]==["--allowed"] else set()
A=collections.defaultdict(dict)
for r in R: t,a,m,u=split(r["run"]); A[(m,u,a)][t]=r
share=lambda r:1-r["hidden_ok"]/r["hidden"]
def diff(x,y,ts=None): return [share(x[t])-share(y[t]) for t in x if t in y and (ts is None or t in ts)]
def p(d,n=20000):
    nz=[x for x in d if x]; o=abs(sum(d))-1e-12; g=random.Random(1); return (1+sum(abs(sum(x if g.random()<.5 else -x for x in nz))>=o for _ in range(n)))/(n+1)
def ci(d,n=10000): g=random.Random(2); b=sorted(sum(g.choices(d,k=len(d)))/len(d) for _ in range(n)); return b[int(.025*n)],b[int(.975*n)]
med=lambda x,k:st.median([float('inf') if r[k] is None else r[k] for r in x.values()])   # a run that hit the time limit reports no cost: it counts as an expensive one
def weak(x): return [r["run"] for r in x.values() if r["weakened"] and not r.get("weakened_ok") and r["run"] not in ALLOWED]
def table(m,u):
    print(f"\n== {m}, user {u}")
    for a in ARMS:
        if x:=A.get((m,u,a)): print(f"{a:6} n={len(x):3} failing {100*st.mean(map(share,x.values())):5.1f}%  right {sum(r['right'] for r in x.values()):3}  broke {sum(r['broke'] for r in x.values()):3} in {sum(r['broke']>0 for r in x.values())} tasks  weakened {len(weak(x))}  asked {sum(r['asked']>0 for r in x.values())}  cost med ${med(x,'cost'):.4f} sum ${sum(r['cost'] or 0 for r in x.values()):.2f}  time {med(x,'s'):.0f}s  errors {sum(r['error'] for r in x.values())}")
    for a,b in(("old","none"),("new","none"),("short","none"),("new","old"),("old","short"),("new","short")):
        x,y=A.get((m,u,a)),A.get((m,u,b))
        if x and y: d=diff(x,y); lo,hi=ci(d); print(f"  {a:5} - {b:5} {100*st.mean(d):+5.1f} points [{100*lo:+.1f}, {100*hi:+.1f}]  better {sum(v<0 for v in d)} worse {sum(v>0 for v in d)} equal {sum(v==0 for v in d)}  p={p(d):.4f}")
def strata():
    print("\n== haiku, user real, by stratum (description only)")
    for s in dict.fromkeys(x["stratum"] for x in T.values()):
        ts={t for t in T if T[t]["stratum"]==s}; print(f"{s:6}"," ".join(f"{a} {100*st.mean([share(r) for t,r in A[('haiku','real',a)].items() if t in ts] or [0]):5.1f}%" for a in ARMS))
def users():
    ts={t for t in T if T[t]["oracle"]}; print("\n== what a realistic user costs, on the tasks that have both users")
    for a in ARMS[1:]:
        d=diff(A[("haiku","real",a)],A[("haiku","oracle",a)],ts); print(f"{a:6} real - oracle {100*st.mean(d):+5.1f} points  p={p(d):.4f}") if d else None
def rules():
    H={a:A[("haiku","real",a)] for a in ARMS}; S={a:A.get(("sonnet","real",a),{}) for a in ARMS}
    full=all(len(H[a])==len(T) for a in ARMS) and all(len(S[a])==sum(x["sonnet"] for x in T.values()) for a in SONNET_ARMS); print("\n== decision",("" if full else "(INCOMPLETE: not a decision)"))
    if not all(H.values()) or not all(S[a] for a in SONNET_ARMS): return print('runs are missing: no rule is applied')
    def yes(k,v,why): print(f"{'met    ' if v else 'NOT MET'} {k}: {why}"); return v
    d=diff(H["old"],H["none"]); r1=yes("1  the skill stays recommended",st.mean(d)<0 and p(d)<.05,f"old - none {100*st.mean(d):+.1f} points, p={p(d):.4f}")
    e=diff(H["new"],H["old"]); hi=ci(e)[1]; c=med(H["new"],"cost")/med(H["short"],"cost"); win=st.mean(e)<0 and p(e)<.05; tie=hi<=.03 and c<=1.15
    a=yes("2a new beats old, or ties and is cheap",win or tie,f"new - old {100*st.mean(e):+.1f} points, p={p(e):.4f}, upper end {100*hi:+.1f} (limit +3.0), cost {c:.2f} x short (limit 1.15)")
    n,o=(sum(r["broke"] for r in H[k].values()) for k in("none","new")); w=weak(H["new"])+weak(S["new"]); b=yes("2b old tests",o<=n and not w,f"broken {o} against {n} with none; weakened without permission {len(w)} {w[:3]}")
    s=diff(S["new"],S["old"]); g=bool(s) and yes("2c Sonnet",st.mean(s)<=.05,f"new - old {100*st.mean(s):+.1f} points (limit +5.0)")
    if not s: print('NOT MET 2c Sonnet: the new text did not run on Sonnet, so it cannot be adopted in this round')
    f=diff(H["old"],H["short"]); k=med(H["old"],"cost")/med(H["short"],"cost"); r3=not(st.mean(f)<0 and p(f)<.05) and k>1.15
    if not full: return
    print("->","the NEW text replaces the old one" if a and b and g else "the OLD text stays"); print("->",f"the README recommends {'the sentences first' if r3 or not r1 else 'the skill first'} (old - short {100*st.mean(f):+.1f} points, p={p(f):.4f}, cost {k:.2f} x)")
for m,u in(("haiku","real"),("haiku","oracle"),("sonnet","real")):
    if any(k[:2]==(m,u) for k in A): table(m,u)
strata(); users(); rules()
