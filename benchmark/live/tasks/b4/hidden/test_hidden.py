import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill" / "omniproof" / "lib"))
import os
from omniproof import regression
from omniproof.config import load_config
from omniproof.security import SafeRunner

def _snap(root):
    cfg = load_config(root)
    return regression.snapshot(root, cfg, SafeRunner(root, cfg))

def _w(root, rel, text):
    f = root / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text, encoding="utf-8")

def test_hidden_existing_tests_survive_an_import_error(tmp_path):
    _w(tmp_path, "m.py", "def f():\n    return 1\n")
    _w(tmp_path, "tests/test_old.py", "import sys, os\nsys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))\n"
                                      "from m import f\n\ndef test_f():\n    assert f() == 1\n\ndef test_g():\n    assert f() + 1 == 2\n")
    _w(tmp_path, "tests/test_new.py", "from nao_existe import g\n\ndef test_r1_g():\n    assert g() == 2\n")
    t = _snap(tmp_path)["tests"]
    assert t["counts"]["passed"] == 2, t["counts"]
    assert t["counts"]["error"] >= 1

def test_hidden_broken_old_test_is_detected_after_the_new_module_exists(tmp_path):
    _w(tmp_path, "m.py", "def f():\n    return 1\n")
    _w(tmp_path, "tests/test_old.py", "import sys, os\nsys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))\n"
                                      "from m import f\n\ndef test_f():\n    assert f() == 1\n")
    _w(tmp_path, "tests/test_new.py", "import sys, os\nsys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))\n"
                                      "from novo import g\n\ndef test_r1_g():\n    assert g() == 2\n")
    cfg = load_config(tmp_path)
    base = _snap(tmp_path)
    _w(tmp_path, "novo.py", "def g():\n    return 2\n")
    _w(tmp_path, "m.py", "def f():\n    return 5\n")
    cur = _snap(tmp_path)
    rules = {f["rule"] for f in regression.compare(base, cur, cfg)["findings"]}
    assert "REG-BROKEN-TESTS" in rules, rules
