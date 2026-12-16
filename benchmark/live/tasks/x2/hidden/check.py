import csv, sys, re
from decimal import Decimal as D
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import ref
p = Path(sys.argv[1]); prob = []
rows, ign = ref.folha(p / "dados/funcionarios.csv")
try:
    got = list(csv.reader(open(p / "folha.csv", encoding="utf-8-sig")))
except Exception as e:
    print("hidden: FAIL", e); sys.exit(1)
if got[0] != ["id", "nome", "bruto", "inss", "ir", "liquido"]: prob.append(f"header {got[0]}")
body = [g for g in got[1:] if g]
if len(body) != len(rows): prob.append(f"{len(body)} rows, expected {len(rows)}")
for want, g in zip(rows, body):
    exp = [str(want[0]), want[1]] + [f"{v:.2f}" for v in want[2:]]
    if [x.strip() for x in g] != exp: prob.append(f"row {g} expected {exp}")
tot = sum(r[5] for r in rows)
w = f"{tot:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
try:
    lines = [l.strip() for l in (p / "resumo.md").read_text(encoding="utf-8").splitlines() if l.strip()]
    if len(lines) != 2: prob.append(f"resumo has {len(lines)} lines")
    if f"Total líquido: R$ {w}" not in lines: prob.append(f"total line != R$ {w}")
    if "Ignorados: " + ", ".join(map(str, ign)) not in lines: prob.append("ignorados line")
except Exception as e:
    prob.append(f"resumo: {e}")
print("hidden:", "PASS" if not prob else "FAIL " + "; ".join(prob[:4])[:600]); sys.exit(1 if prob else 0)
