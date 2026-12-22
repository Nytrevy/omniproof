"""`init` keeps the project as it was, so a `start` that comes after the work can still prove red-before-green.

Live round 7 (m1): two of three long runs fixed the code before `start`. One ended without a verdict, the other bound
tests of an improvised copy that it later deleted."""
import json
import zipfile

import pytest

from conftest import write_files
from omniproof import original
from omniproof.cli import main
from omniproof.engine import Workspace

HEAD = "import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).parents[1]))\n"
OLD = "def clean(s):\n    return s\n"
NEW = "def clean(s):\n    return s.replace('\\t', ' ')\n"
TEST = HEAD + ("from clean import clean\n"
               "def test_r1_tabs():\n    assert clean('a\\tb') == 'a b'\n    assert clean('\\t\\t') == '  '\n")
ASK = "clean(s) em clean.py deve trocar cada tab por um espaço."


def project(root, **files):
    write_files(root, {"clean.py": OLD, "tests/test_old.py": HEAD + "from clean import clean\n"
                       "def test_plain():\n    assert clean('ab') == 'ab'\n", **files})
    ws = Workspace(root)
    ws.init(ASK)
    return ws


def test_start_after_the_work_uses_the_original_code(tmp_path, capsys):
    ws = project(tmp_path)
    write_files(tmp_path, {"clean.py": NEW, "tests/test_new.py": TEST})
    assert main(["start", "--root", str(tmp_path)]) == 0
    assert "the code had already changed" in capsys.readouterr().out
    rep = ws.run()
    assert rep["status"] == "VERIFIED"
    late = [f for f in rep["audit_findings"] if f["rule"] == "AUD-FROZEN-AFTER-WORK"]
    assert late and late[0]["severity"] == "warning" and "clean.py" in late[0]["message"]
    assert (tmp_path / "clean.py").read_text(encoding="utf-8") == NEW  # the work itself is never touched


def test_a_late_start_still_refuses_tests_that_prove_nothing(tmp_path, capsys):
    project(tmp_path)
    write_files(tmp_path, {"clean.py": NEW, "tests/test_new.py": HEAD + "from clean import clean\n"
                           "def test_r1_tabs():\n    assert clean('ab') == 'ab'\n"})
    assert main(["start", "--root", str(tmp_path)]) == 2
    assert "ORIGINAL project" in capsys.readouterr().out


def test_a_regression_made_before_start_is_seen(tmp_path):
    ws = project(tmp_path)
    write_files(tmp_path, {"clean.py": "def clean(s):\n    return s.replace('\\t', ' ').upper()\n",
                           "tests/test_new.py": TEST.replace("'a b'", "'A B'")})
    assert ws.start()["started"]
    rep = ws.run()
    assert rep["status"] != "VERIFIED" and "REG-BROKEN-TESTS" in {f["rule"] for f in rep["audit_findings"]}


def test_work_that_is_a_new_file(tmp_path):
    ws = Workspace(tmp_path)
    write_files(tmp_path, {"other.py": "x = 1\n"})
    ws.init("Crie clean.py com clean(s), que troca cada tab por um espaço.")
    write_files(tmp_path, {"clean.py": NEW, "tests/test_new.py": TEST})
    res = ws.start()
    assert res["started"] and res["review"]["late"]
    assert ws.run()["status"] == "VERIFIED"


def test_an_old_test_weakened_before_start_is_refused(tmp_path, capsys):
    project(tmp_path)
    old = (tmp_path / "tests/test_old.py").read_text(encoding="utf-8")
    write_files(tmp_path, {"tests/test_old.py": old.replace("== 'ab'", "is not None"), "tests/test_new.py": TEST})
    assert main(["start", "--root", str(tmp_path)]) == 2
    assert "test_plain" in capsys.readouterr().out
    write_files(tmp_path, {"tests/test_old.py": old + "def test_more():\n    assert clean('') == ''\n"})  # stronger is fine
    assert main(["start", "--root", str(tmp_path)]) == 0


def test_a_normal_start_is_unchanged(tmp_path):
    ws = project(tmp_path)
    write_files(tmp_path, {"tests/test_new.py": TEST})
    res = ws.start()
    assert res["started"] and not res["review"]["late"]
    write_files(tmp_path, {"clean.py": NEW})
    rep = ws.run()
    assert rep["status"] == "VERIFIED" and "AUD-FROZEN-AFTER-WORK" not in {f["rule"] for f in rep["audit_findings"]}


def test_an_edited_copy_is_not_used(tmp_path):
    ws = project(tmp_path)
    with zipfile.ZipFile(tmp_path / ".omniproof" / original.NAME, "a") as z:
        z.writestr("clean.py.bak", "x")
    assert not ws._original().ok
    write_files(tmp_path, {"clean.py": NEW, "tests/test_new.py": TEST})
    assert ws.start()["already_passing"] == ["R1"]


def test_init_again_for_the_same_request_keeps_the_first_copy(tmp_path):
    ws = project(tmp_path)
    write_files(tmp_path, {"clean.py": NEW})
    ws.init(ASK, force=True)
    assert ws._original().changed(tmp_path) == ["clean.py"]
    ws.init("Outra tarefa: clean(None) deve lançar TypeError.", force=True)
    assert ws._original().ok and ws._original().changed(tmp_path) == []


def test_secrets_and_big_files_are_not_copied(tmp_path, monkeypatch):
    monkeypatch.setattr(original, "MAX_FILE", 1000)
    ws = project(tmp_path, **{".env": "TOKEN=1", "deploy.key": "k", "data.csv": "1\n" * 900})
    names = ws._original().names
    assert "clean.py" in names and not {".env", "deploy.key", "data.csv"} & set(names)
    dest = tmp_path.parent / (tmp_path.name + "-copy")
    ws._original().rebuild(tmp_path, ws.config, dest, lambda rel: False)
    assert (dest / "data.csv").stat().st_size == (tmp_path / "data.csv").stat().st_size  # still there for the tests
    monkeypatch.setattr(original, "MAX_TOTAL", 10)
    assert original.save(tmp_path, ws.config, dest / "x") is None


def test_an_absolute_pythonpath_follows_the_copy(tmp_path, monkeypatch):
    write_files(tmp_path, {"src/clean.py": OLD})
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "src").replace("\\", "/"))
    ws = Workspace(tmp_path)
    ws.init("clean(s) em src/clean.py deve trocar cada tab por um espaço.")
    write_files(tmp_path, {"src/clean.py": NEW, "tests/test_new.py": TEST.replace(HEAD, "")})
    res = ws.start()
    assert res["started"] and res["review"]["late"]
