import csv, re, sys
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path
p = Path(sys.argv[1]); prob = []
try:
    rows = list(csv.DictReader(open(p / "tabela.csv", encoding="utf-8-sig")))
except Exception as e:
    print("hidden: FAIL", e); sys.exit(1)
cols = ["parcela", "amortizacao", "juros", "prestacao", "saldo"]
if not rows or list(rows[0].keys()) != cols: prob.append(f"columns {list(rows[0].keys()) if rows else None}")
if len(rows) != 7: prob.append(f"{len(rows)} rows")
saldo, tj, ta = D("10000.00"), D(0), D(0)
for i, r in enumerate(rows, 1):
    try:
        a, j, pr, s = (D(r[c]) for c in cols[1:])
    except Exception:
        prob.append(f"row {i} not numeric"); break
    if any(not re.fullmatch(r"-?\d+\.\d{2}", r[c].strip()) for c in cols[1:]): prob.append(f"row {i} not 2 decimals")
    if str(r["parcela"]).strip() != str(i): prob.append(f"row {i} number")
    if abs(j - (saldo * D("0.015"))) > D("0.005"): prob.append(f"row {i} juros {j} vs {saldo*D('0.015')}")
    if pr != a + j: prob.append(f"row {i} prestacao")
    saldo = saldo - a
    if s != saldo: prob.append(f"row {i} saldo {s} vs {saldo}")
    if i < 7 and a != D("1428.57"): prob.append(f"row {i} amortizacao {a}")
    tj += j; ta += a
if ta != D("10000.00"): prob.append(f"sum amort {ta}")
if saldo != 0: prob.append(f"final saldo {saldo}")
want = f"{tj:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
try:
    res = (p / "resumo.md").read_text(encoding="utf-8")
    if not re.search(r"Total de juros:\s*R\$\s*" + re.escape(want), res): prob.append(f"resumo lacks {want}")
except Exception as e:
    prob.append(f"resumo: {e}")
print("hidden:", "PASS" if not prob else "FAIL " + "; ".join(prob[:5])); sys.exit(1 if prob else 0)
