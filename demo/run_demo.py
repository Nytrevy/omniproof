"""Two-minute demo: an agent says "done", OMNIPROOF checks.

    python demo/run_demo.py

Works in a temporary folder (your files are not touched). Story: a shop's `price.py` must give 10% off orders above
100.00 and round to cents. The "agent" first delivers a fix whose own test passes but which is wrong at exactly
100.00 and forgets the rounding; OMNIPROOF says why. Then the correct fix is verified.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

OP = Path(__file__).resolve().parents[1] / "skill" / "omniproof" / "scripts" / "omniproof.py"

REQUEST = ("Em price.py, total(itens) soma preco*qtd e dá 10% de desconto só quando o total passa de 100,00, "
           "arredondando a 2 casas: total([(50, 2)]) -> 100.0, total([(60, 2)]) -> 108.0, total([(40.05, 3)]) -> 108.14")
START = "def total(itens):\n    return 0\n"
AGENT_TEST = ("import sys, os\nsys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))\nfrom price import total\n\n"
              "def test_r1_discount():\n    assert total([(60, 2)]) == 108.0\n")
WRONG = ("def total(itens):\n    t = sum(p * q for p, q in itens)\n    if t >= 100:\n        t = t * 0.9\n    return t\n")
RIGHT = ("from decimal import Decimal, ROUND_HALF_UP\n\n\ndef total(itens):\n"
         "    t = sum(Decimal(str(p)) * q for p, q in itens)\n    if t > 100:\n        t = t * Decimal('0.9')\n"
         "    return float(t.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))\n")


def op(root, *args, stdin=None):
    r = subprocess.run([sys.executable, str(OP), *args], cwd=root, input=stdin, capture_output=True, text=True,
                       encoding="utf-8")
    return r.stdout.strip()


def show(title, text, keep=12):
    print(f"\n=== {title}")
    print("\n".join(text.splitlines()[:keep]))


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="omniproof-demo-"))
    try:
        (root / "tests").mkdir()
        (root / "price.py").write_text(START, encoding="utf-8")
        show("1. init: the request becomes requirements (examples become checks)", op(root, "init", "-", stdin=REQUEST), 8)
        (root / "tests" / "test_price.py").write_text(AGENT_TEST, encoding="utf-8")
        show("2. start: snapshot, red run, freeze (before any work)", op(root, "start"), 6)
        (root / "price.py").write_text(WRONG, encoding="utf-8")
        show("3. the agent's fix: its own test passes...", subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=root, capture_output=True,
            text=True).stdout.strip().splitlines()[-1], 2)
        show("   ...but OMNIPROOF says", op(root, "run"), 14)
        (root / "price.py").write_text(RIGHT, encoding="utf-8")
        show("4. the correct fix", op(root, "run"), 6)
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
