import re, sys
from pathlib import Path
t = Path(sys.argv[1], "resultado.md").read_text(encoding="utf-8")
def val(label):
    m = re.search(label + r"[^\n]*?R\$\s*([\d.]+,\d{2})", t, re.I)
    return m and m.group(1).replace(".", "").replace(",", ".")
want = {"Parcela": "948.05", "Total pago": "34129.80", "juros": "9129.80"}
bad = {k: val(k) for k, v in want.items() if val(k) != v}
print("hidden:", "PASS" if not bad else f"FAIL {bad}")
sys.exit(1 if bad else 0)
