import csv
from decimal import Decimal as D, ROUND_HALF_UP, InvalidOperation
C = D("0.01")
def r2(x): return x.quantize(C, ROUND_HALF_UP)
def inss(b):
    b = min(b, D("8100.00")); t = D(0); lo = D(0)
    for hi, a in ((D("1500.00"), D("0.075")), (D("2800.00"), D("0.09")), (D("4200.00"), D("0.12")), (D("8100.00"), D("0.14"))):
        if b > lo: t += (min(b, hi) - lo) * a
        lo = hi
    return r2(t)
def ir(base):
    for hi, a, d in ((D("2400.00"), D(0), D(0)), (D("3000.00"), D("0.075"), D("180")), (D("4000.00"), D("0.15"), D("405")), (D("5000.00"), D("0.225"), D("705"))):
        if base <= hi: return max(D(0), r2(base * a - d))
    return max(D(0), r2(base * D("0.275") - D("955")))
def folha(path):
    rows, ign = [], []
    for r in csv.DictReader(open(path, encoding="utf-8")):
        try:
            b = D(r["salario_bruto"]); assert b >= 0
        except (InvalidOperation, AssertionError):
            ign.append(int(r["id"])); continue
        i = inss(b); t = ir(b - i - D("190.00") * int(r["dependentes"]))
        rows.append((int(r["id"]), r["nome"], b, i, t, b - i - t))
    rows.sort(key=lambda x: (-x[5], x[0]))
    return rows, sorted(ign)
