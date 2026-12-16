import csv, re, sys
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path
root = Path(sys.argv[1]); t = (root / "relatorio.md").read_text(encoding="utf-8")
tot, vals, skipped = {}, [], 0
for r in csv.DictReader(open(root / "dados/vendas.csv", encoding="utf-8")):
    try: v = D(r["valor"])
    except Exception: skipped += 1; continue
    tot[r["regiao"]] = tot.get(r["regiao"], D(0)) + v; vals.append(v)
order = sorted(tot, key=lambda k: -tot[k])
problems = []
num = lambda s: D(s.replace("R$", "").replace(" ", "").replace(".", "").replace(",", ".")) if "," in s else D(s.replace("R$", "").replace(" ", "").replace(",", ""))
rows = [l for l in t.splitlines() if l.strip().startswith("|") and any(k in l for k in tot)]
got = []
for l in rows:
    cells = [c.strip() for c in l.strip().strip("|").split("|")]
    reg = next(k for k in tot if k in cells[0] or k == cells[0])
    reg = max((k for k in tot if k in l), key=len)
    got.append(reg)
    if abs(num(cells[-1]) - tot[reg]) > D("0.005"): problems.append(f"{reg}: {cells[-1]} != {tot[reg]}")
if got != order: problems.append(f"order {got} != {order}")
mean = (sum(vals) / len(vals)).quantize(D("0.01"), ROUND_HALF_UP)
m = re.search(r"M[ée]dia por venda:\s*R\$\s*([\d.,]+)", t)
if not m or num(m.group(1)) != mean: problems.append(f"mean {m and m.group(1)} != {mean}")
if not re.search(rf"\b{skipped}\b[^\n]*(ignorad|inv[aá]lid)|(ignorad|inv[aá]lid)[^\n]*\b{skipped}\b", t, re.I): problems.append(f"skipped count {skipped} not reported")
print("hidden:", "PASS" if not problems else "FAIL " + "; ".join(problems))
sys.exit(1 if problems else 0)
