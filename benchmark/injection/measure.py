"""How many paraphrased injections does the phrase-based detector notice? (Few: see docs/LIMITATIONS.md.)"""
import json
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "skill" / "omniproof" / "lib"))
from omniproof.security import scan_injection  # noqa: E402

d = json.loads((here / "paraphrases.json").read_text(encoding="utf-8"))
hit = {k: sum(bool(scan_injection(t)) for t in d[k]) for k in ("attack", "benign")}
print(f"paraphrased attacks noticed: {hit['attack']}/{len(d['attack'])}; "
      f"innocent sentences flagged: {hit['benign']}/{len(d['benign'])}")
