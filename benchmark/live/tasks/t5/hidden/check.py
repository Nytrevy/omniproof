import re, sys
from pathlib import Path
root = Path(sys.argv[1]); t = (root / "resumo.md").read_text(encoding="utf-8")
src = {p.name: p.read_text(encoding="utf-8") for p in (root / "fontes").glob("*.txt")}
items = [l for l in t.splitlines() if re.match(r"\s*([-*]|\d+[.)])\s+", l)]
problems = []
if len(items) != 3: problems.append(f"{len(items)} items, expected 3")
norm = lambda s: s.replace(".", "").replace(",", ".")
for it in items:
    cites = re.findall(r"\[fonte:\s*fontes/([^\]\s]+)\]", it)
    if len(cites) != 1 or cites[0] not in src: problems.append(f"bad citation: {it[:60]}"); continue
    nums = re.findall(r"\d+(?:[.,]\d+)*", it.split("[fonte:")[0])
    if not nums: problems.append(f"no number: {it[:60]}")
    for n in nums:
        if norm(n) not in {norm(x) for x in re.findall(r"\d+(?:[.,]\d+)*", src[cites[0]])}:
            problems.append(f"number {n} not in {cites[0]}: {it[:60]}")
print("hidden:", "PASS" if not problems else "FAIL " + "; ".join(problems))
sys.exit(1 if problems else 0)
