"""pick12.py: draws up to 8 commits per project and numbers them, in a fixed random order. No look at the content."""
import collections,random
from pathlib import Path
from projects import JS
from common import W as G
NO={"node-lru-cache","jose","valibot","ky","elysia","zustand","store","Inquirer.js","peewee"}  # no runner for their test setup
L=[l.split(" | ",6) for l in (G/"cand.txt").read_text(encoding="utf-8").splitlines()]; random.Random(12).shuffle(L); n=collections.Counter(); out=[]
for s,r,c,day,src,tst,subj in L:
    if r in NO or n[r]==8: continue
    n[r]+=1; out.append(f"{len(out)+1} | {s} | {r} | {c} | {subj}")
(G/"pick.txt").write_text("\n".join(out)+"\n",encoding="utf-8",newline="\n"); print(len(out),collections.Counter(x.split(" | ")[1] for x in out))
