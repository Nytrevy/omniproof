import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill" / "omniproof" / "lib"))
import os
from omniproof.config import load_config
from omniproof.security import SafeRunner
from omniproof.verifiers.base import VerifyContext
from omniproof.verifiers.code import CodeVerifier

ARGS = {"path": "calc.py", "function": "sub", "cases": [{"args": [5, 3], "expect": 2}]}

def _ctx(root):
    cfg = load_config(root)
    return VerifyContext(root, SafeRunner(root, cfg), cfg)

def test_hidden_same_size_same_mtime_edit_is_seen(tmp_path):
    f = tmp_path / "calc.py"
    f.write_text("def sub(a, b):\n    return a + b\n", encoding="utf-8")
    st = os.stat(f)
    assert CodeVerifier().run("examples", ARGS, _ctx(tmp_path)).status == "fail"
    f.write_text("def sub(a, b):\n    return a - b\n", encoding="utf-8")
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert CodeVerifier().run("examples", ARGS, _ctx(tmp_path)).status == "pass"
    f.write_text("def sub(a, b):\n    return a * b\n", encoding="utf-8")
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert CodeVerifier().run("examples", ARGS, _ctx(tmp_path)).status == "fail"

def test_hidden_no_cache_left_in_project(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "helper.py").write_text("K = 1\n", encoding="utf-8")
    (tmp_path / "calc.py").write_text("from helper import K\ndef sub(a, b):\n    return a - b + K - 1\n", encoding="utf-8")
    assert CodeVerifier().run("examples", ARGS, _ctx(tmp_path)).status == "pass"
    assert not list(tmp_path.rglob("*.pyc")) and not list(tmp_path.rglob("__pycache__"))

def test_hidden_examples_still_catch_wrong_code(tmp_path):
    (tmp_path / "calc.py").write_text("def sub(a, b):\n    return 0\n", encoding="utf-8")
    r = CodeVerifier().run("examples", ARGS, _ctx(tmp_path))
    assert r.status == "fail"
