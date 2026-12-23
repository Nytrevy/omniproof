"""mine12.py: every commit written since 2026-11-01 (after both models' training data) that adds 10-170 source lines and 15+ test lines."""
import collections,os,re,subprocess,sys
from pathlib import Path
from common import SRC,W as G
STRATA={"pylib":"networkx pygments markdown-it-py babel tomlkit pydantic-settings pyparsing cachetools wcwidth attrs more-itertools marshmallow lark pluggy packaging click humanize",
"http":"hono h3 fastify koa starlette werkzeug ws httpx uvicorn fastapi falcon python-multipart urllib3 requests h11 pyjwt authlib body-parser jose elysia middy axios litestar sanic websockets","state":"sqlite-utils datasette filelock anyio trio typer clack yargs peewee huey alembic apscheduler aiosqlite zustand jotai nanostores keyv Inquirer.js llm xstate store watchfiles python-prompt-toolkit","jslib":"zod node-lru-cache immer valibot fast-check remeda es-toolkit ky qs node-semver cac"}
IST=re.compile(r"(^|/)(tests?|__tests__|testing)/|(^|/)test_[^/]*\.py$|[._](test|spec)\.\w+$|_test\.py$|(^|/)test[^/]*\.(js|ts|mjs)$"); CODE=re.compile(r"\.(py|js|ts|mjs|cjs|tsx|mts)$")
SKIP=re.compile(r"(^|/)(docs?|examples?|bench\w*|scripts?|website|node_modules|dist|perf\w*|fixtures?|snapshots?)/|setup\.py$|conf(ig)?\.\w+$|\.d\.ts$|(test-d|types?\.test)\.ts$")
WORDS=re.compile(r"(?i)\b(typo|lint|ruff|black|bump|release|typing|types?:|mypy|pyupgrade|ci\b|drop support|refactor|pre-commit|changelog|coverage|docs?:|merge|chore|revert|style|build)\b")
def commits(r):
    t=subprocess.run(["git","-C",str(SRC/r),"log","--no-merges","--since=2026-11-01","--no-renames","--numstat","--format=@%h %P|%as %s"],capture_output=True,text=True,encoding="utf-8",errors="replace").stdout
    for c in t.split("\n@"):
        h,*ls=c.lstrip("@").splitlines() or [""]
        if not h or "|" not in h: continue
        a,b=h.split("|",1); sha,*par=a.split(); day,_,subj=b.partition(" "); src=tst=0; fs,tf=[],[]
        for l in ls:
            p=l.split("\t")
            if len(p)!=3 or p[0]=="-" or not CODE.search(p[2]) : continue
            if IST.search(p[2]) and not re.search(r"\.d\.ts$|test-d|types?\.test",p[2]): tst+=int(p[0]); tf.append(p[2])
            elif not SKIP.search(p[2]): src+=int(p[0]); fs.append(p[2])
        if len(par)==1 and day>="2026-11-01" and not WORDS.search(subj) and 10<=src<=170 and tst>=15 and 1<=len(fs)<=4 and 1<=len(tf)<=3: yield sha,day,src,tst,subj
if __name__=="__main__":
    out=[]
    for s,rs in STRATA.items():
        n=collections.Counter()
        for r in rs.split():
            for c in commits(r): out.append((s,r,*c)); n[r]+=1
        print(s,sum(n.values()),dict(n))
    (G/"cand.txt").write_text("\n".join(" | ".join(map(str,x)) for x in out)+"\n",encoding="utf-8",newline="\n")
