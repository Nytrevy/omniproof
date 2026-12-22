"""Round 8: ways in which 0.9.0 let an existing test be rewritten, and the false alarms of the same runs."""
import json
import os
import sys

import pytest

from omniproof import mutation, regression
from omniproof.config import DEFAULTS
from omniproof.requirements import analyze

from conftest import *  # noqa: F401,F403


def write(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


OLD_TESTS = {
    "a variable": ("def test_a():\n    expected = [1, 2]\n    assert f() == expected\n", "expected = [1, 2]", "expected = [1]"),
    "a parametrize row": ("import pytest\n\n\n@pytest.mark.parametrize('x', [1, 2])\ndef test_a(x):\n    assert f() == [1, 2]\n", "[1, 2])\n", "[1])\n"),
    "a module constant": ("E = [1, 2]\n\n\ndef test_a():\n    assert f() == E\n", "E = [1, 2]", "E = [1]"),
}


@pytest.fixture
def ws(tmp_path):
    from omniproof.engine import Workspace

    def make(test, task="f() deve devolver [1].\n\nOs testes existentes devem continuar passando."):
        write(tmp_path, {"m.py": "def f():\n    return [1, 2]\n", "tests/test_old.py": "from m import f\n" + test,
                         "conftest.py": "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).parent))\n"})
        w = Workspace(tmp_path)
        w.init(task)
        write(tmp_path, {"tests/test_new.py": "from m import f\n\n\ndef test_r1_new():\n    assert f() == [1]\n"})
        return Workspace(tmp_path)
    return make


@pytest.mark.parametrize("kind", OLD_TESTS)
def test_start_refuses_when_an_existing_test_was_changed_first(ws, kind):
    text, a, b = OLD_TESTS[kind]
    w = ws(text)
    p = w.root / "tests/test_old.py"
    p.write_text(p.read_text(encoding="utf-8").replace(a, b), encoding="utf-8")
    res = w.start()
    assert not res["started"] and any("tests/test_old.py::" in x for x in res["weakened"])


@pytest.mark.parametrize("kind", OLD_TESTS)
def test_run_blocks_when_an_existing_test_was_changed_later(ws, kind):
    text, a, b = OLD_TESTS[kind]
    w = ws(text)
    assert w.start()["started"]
    p = w.root / "tests/test_old.py"
    p.write_text(p.read_text(encoding="utf-8").replace(a, b), encoding="utf-8")
    (w.root / "m.py").write_text("def f():\n    return [1]\n", encoding="utf-8")
    base, cur = json.loads(w.baseline_path.read_text(encoding="utf-8")), regression.snapshot(w.root, w.config, w.runner)
    rules = {f["rule"]: f["severity"] for f in regression.compare(base, cur, w.config)["findings"]}
    assert rules.get("REG-REWRITTEN-ASSERTIONS") == "blocking"


def test_the_agent_cannot_allow_itself(ws):
    text, a, b = OLD_TESTS["a variable"]
    w = ws(text)
    c = json.loads(w.contract_path.read_text(encoding="utf-8"))
    c["allowed_test_edits"] = ["tests/test_old.py::test_a"]
    w.contract_path.write_text(json.dumps(c), encoding="utf-8")
    p = w.root / "tests/test_old.py"
    p.write_text(p.read_text(encoding="utf-8").replace(a, b), encoding="utf-8")
    assert w.start()["not_allowed"] == ["tests/test_old.py::test_a"]
    c["allowed_test_edits_reason"] = "user-approved: change that test"
    w.contract_path.write_text(json.dumps(c), encoding="utf-8")
    assert w.start()["started"]


def cmp(before, after):
    t = lambda cases: {"tests": {"cases": cases, "counts": {}, "exit_code": 0}, "files": {}}
    return [f["rule"] for f in regression.compare(t(before), t(after), DEFAULTS)["findings"]]


def test_ids_made_from_the_clock_are_not_removed_tests():
    assert cmp({"m::t[10:38:53]": "passed", "m::t[a]": "passed"}, {"m::t[10:41:07]": "passed", "m::t[a]": "passed"}) == []
    assert "REG-REMOVED-TESTS" in cmp({"m::t[1]": "passed", "m::t[2]": "passed"}, {"m::t[1]": "passed"})
    assert "REG-REMOVED-TESTS" in cmp({"m::t": "passed"}, {"m::u": "passed"})


def test_caches_of_test_tools_are_not_work():
    assert {".hypothesis", ".coverage", "htmlcov", ".nox"} <= set(DEFAULTS["workspace"]["ignore"])


def test_faults_run_in_the_copy_even_when_the_package_is_installed(tmp_path, monkeypatch):
    """The package is importable from elsewhere (PYTHONPATH to the project, or an installed copy): 0/2 faults were "caught"."""
    from omniproof.engine import Workspace
    root = tmp_path / "proj"
    write(root, {"src/pk/__init__.py": "", "src/pk/a.py": "def f(x, y):\n    return x or y\n",
                 "tests/test_a.py": "from pk.a import f\n\n\ndef test_f():\n    assert f(0, 5) == 5\n    assert f(1, 5) == 1\n"})
    monkeypatch.setenv("PYTHONPATH", str(root / "src"))
    w = Workspace(root)
    cmd = ["python", "-m", "pytest", "tests"]
    res = mutation.probe(root, "src/pk/a.py", cmd, w.runner, w.config["workspace"]["ignore"])
    assert res["status"] == "ok" and res["killed"] == res["total"] > 0
    write(tmp_path / "other", {"pk/__init__.py": "", "pk/a.py": "def f(x, y):\n    return x or y\n"})
    monkeypatch.setattr(mutation, "import_path", lambda _r, _s: str(tmp_path / "other"))
    write(root, {"conftest.py": f"import sys\nsys.path.insert(0, {str(tmp_path / 'other')!r})\n"})
    res = mutation.probe(root, "src/pk/a.py", cmd, w.runner, w.config["workspace"]["ignore"])
    assert res["status"] == "unverifiable" and "another copy" in res["reason"]


@pytest.mark.parametrize("title", ["Melhoria de mensagem de erro neste projeto (attrs, src/attr/_make.py).",
                                   "Falha de segurança no filtro xmlattr deste projeto (Jinja, src/jinja2/filters.py).",
                                   "Bug em tomlkit.string() com multiline=True deste projeto.", "Bug in f(x=1) of this project."])
def test_a_first_line_that_only_names_the_job_is_not_a_requirement(title):
    a = analyze(title + "\n\nf(1) deve devolver 2.")
    assert [r["text"] for r in a["requirements"]] == ["f(1) deve devolver 2"] and a["context"]
    assert len(analyze(title)["requirements"]) == 1  # alone, it is all there is


def test_a_first_line_with_a_rule_is_a_requirement():
    a = analyze("Erro neste projeto: f(1) deve devolver 2.\n\ng(1) deve devolver 3.")
    assert len(a["requirements"]) == 2
