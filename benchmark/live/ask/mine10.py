import subprocess,re,json
from pathlib import Path
S=Path(__file__).resolve().parent.parent/"oss"; out=[]
used=set(re.findall(r"\b[0-9a-f]{7}\b",(S.parent/"r9/build.py").read_text(encoding="utf-8")))
for f in list(S.parent.glob("**/conflict*.txt"))[:3]+list((S.parent/"guard").glob("found-*.txt")): used|={h[:7] for h in re.findall(r"\b[0-9a-f]{7,40}\b",f.read_text(encoding="utf-8",errors="replace"))} if f.name.startswith("conflict") else set()
import os
R=Path(os.environ["OMNIPROOF_REPO"])/"benchmark/live"
for f in R.rglob("*"):
    if f.is_file() and f.suffix in(".json",".md",".txt",".py",".tsv") and f.stat().st_size<400000: used|={h[:7] for h in re.findall(r"\b[0-9a-f]{7,40}\b",f.read_text(encoding="utf-8",errors="replace"))}
for r in sorted(S.iterdir()):
    if r.name in("networkx","werkzeug","bleach","slugify"): continue
    t=subprocess.run(["git","-C",str(r),"log","--no-merges","--since=2020-06-01","--numstat","--format=@%h %cd %s","--date=short"],capture_output=True,text=True,encoding="utf-8",errors="replace").stdout
    n=0
    for c in t.split("\n@"):
        h,*ls=c.lstrip("@").splitlines() or [""]; src=tst=fs=0; tf=[]
        for l in ls:
            p=l.split("\t")
            if len(p)!=3 or p[0]=="-" or not p[2].endswith(".py"): continue
            if re.search(r"(^|/)tests?/|test_|_test|testing/",p[2]): tst+=int(p[0]); tf.append(p[2])
            elif not re.search(r"setup\.py|conf\.py|docs/|bench",p[2]): src+=int(p[0]); fs+=1
        if h[:7] in used or re.search(r"(?i)\b(typo|lint|ruff|black|bump|release|typing|mypy|pyupgrade|ci\b|drop support|refactor|pre-commit|changelog|coverage|docs?:|merge)",h): continue
        if 10<=src<=170 and tst>=15 and 1<=fs<=4 and 1<=len(tf)<=3: out.append((r.name,h[:110],src,tst,fs)); n+=1
    print(r.name,n)
Path("cand.txt").write_text("\n".join(" | ".join(map(str,x)) for x in out),encoding="utf-8")
print(len(out),len(used))
