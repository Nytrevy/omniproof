import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill" / "omniproof" / "lib"))
from omniproof.config import load_config
from omniproof.security import SafeRunner
from omniproof.verifiers.base import VerifyContext
from omniproof.verifiers.calc import CalcVerifier

def _run(tmp_path, args):
    cfg = load_config(tmp_path)
    return CalcVerifier().run("expression", args, VerifyContext(tmp_path, SafeRunner(tmp_path, cfg), cfg))

def test_hidden_huge_values_do_not_crash(tmp_path):
    for e in ("10**40", "10**60", "-(10**45)"):
        r = _run(tmp_path, {"expr": e, "claimed": "5"})
        assert r.status == "fail", (e, r.status, r.summary)
    assert _run(tmp_path, {"expr": "10**30", "claimed": "1e30"}).status == "pass"
    assert _run(tmp_path, {"expr": "10**40", "claimed": "1e40"}).status == "pass"

def test_hidden_readable_difference(tmp_path):
    r = _run(tmp_path, {"expr": "50000*0.0149/(1-(1+0.0149)**-48)", "claimed": "1399.99"})
    assert r.status == "fail"
    diff = str(r.data.get("difference", ""))
    assert diff and len(diff) < 20, diff
    assert "E" not in str(r.data.get("computed", "")).upper()

def test_hidden_no_scientific_notation_for_plain_numbers(tmp_path):
    r = _run(tmp_path, {"expr": "2600", "claimed": "2500"})
    assert r.status == "fail"
    text = r.summary + " " + str(r.data.get("computed", ""))
    assert "2600" in text and "E+" not in text.upper()

def test_hidden_comparison_unchanged(tmp_path):
    assert _run(tmp_path, {"expr": "25000*0.02", "claimed": "500"}).status == "pass"
    assert _run(tmp_path, {"expr": "25000*0.02", "claimed": "500.01"}).status == "fail"
    assert _run(tmp_path, {"expr": "1/3", "claimed": "0.33"}).status == "pass"
