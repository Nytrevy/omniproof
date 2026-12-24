"""The light mode (guard/guard.py): an existing test loses nothing without the user's word; additions are free."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parent.parent / "guard/guard.py"
sys.path.insert(0, str(GUARD.parent))
import guard  # noqa: E402

OLD = '''import pytest
from m import f

LIMIT = 3


@pytest.mark.parametrize("a,b", [(1, 2), (2, 3)])
def test_table(a, b):
    assert f(a) == b


def test_one():
    """doc"""
    r = f(1)
    assert r == 2
    with pytest.raises(ValueError):
        f(-1)


class TestX:
    def test_in(self):
        assert f(LIMIT) == 4
'''


def lost(new, old=OLD, rel="tests/test_m.py"):
    return guard.lost(rel, old, new)


# ---------------------------------------------------------------- additions are free

@pytest.mark.parametrize("a,b", [
    ("(2, 3)]", "(2, 3), (5, 6)]"),
    ("[(1, 2)", "[(0, 1), (1, 2)"),
    ("    assert r == 2\n", "    assert r == 2\n    assert r != 3\n"),
    ("    assert r == 2\n", "    assert r == 2\n    r = f(2)\n    assert r == 3\n"),
    ('"""doc"""', '"""another text"""'),
    ("from m import f", "from m import f, g"),
    ("class TestX:\n", "class TestX:\n    def test_new(self):\n        return None\n\n"),
    ("LIMIT = 3\n", "LIMIT = 3\nOTHER = 4\n"),
    ("def test_one", "def test_two():\n    pytest.skip('later')\n\n\ndef test_one"),
    ("    r = f(1)\n", "    r = f(1)  # a comment\n\n"),
])
def test_additions_are_free(a, b):
    assert a in OLD
    assert lost(OLD.replace(a, b, 1)) == []


def test_reordering_tests_in_a_class_is_free():
    old = "class T:\n    def test_a(self):\n        assert 1\n    def test_b(self):\n        assert 2\n"
    assert lost("class T:\n    def test_b(self):\n        assert 2\n    def test_a(self):\n        assert 1\n", old) == []


def test_reusing_a_name_after_it_was_read_is_free():
    old = "def test_a():\n    r = f(1)\n    assert r == 1\n    r = f(3)\n    assert r == 3\n"
    assert lost(old.replace("    r = f(3)", "    r = f(2)\n    assert r == 2\n    r = f(3)"), old) == []


# ---------------------------------------------------------------- losses are seen

@pytest.mark.parametrize("a,b,name", [
    ("(2, 3)]", "(2, 4)]", "test_table"),
    ("(1, 2), ", "", "test_table"),
    ("(2, 3)]", "(2, 3), pytest.param(1, 2, marks=pytest.mark.skip)]", "test_table"),
    ("assert r == 2", "assert r == 3", "test_one"),
    ("assert r == 2", "assert r", "test_one"),
    ("    assert r == 2\n", "", "test_one"),
    ("    r = f(1)\n", "    r = f(1)\n    r = 2\n", "test_one"),
    ("    r = f(1)\n", "    return\n    r = f(1)\n", "test_one"),
    ("    r = f(1)\n", "    pytest.skip('x')\n    r = f(1)\n", "test_one"),
    ("    r = f(1)\n", "    if True:\n        return\n    r = f(1)\n", "test_one"),
    ("raises(ValueError)", "raises(Exception)", "test_one"),
    ("def test_one", "@pytest.mark.xfail\ndef test_one", "test_one"),
    ("def test_one", "def check_one", "test_one (removed)"),
    ("assert f(LIMIT) == 4", "assert f(LIMIT) == 5", "TestX.test_in"),
    ("LIMIT = 3", "LIMIT = 4", "`LIMIT = 3`"),
    ("class TestX:", "class TestX(Base):", "TestX"),
])
def test_losses_are_seen(a, b, name):
    assert a in OLD
    assert name in " ".join(lost(OLD.replace(a, b, 1)))


@pytest.mark.parametrize("extra", ["pytestmark = pytest.mark.skip\n", "LIMIT = 9\n", "def test_one():\n    pass\n",
                                   "__test__ = False\n", "collect_ignore = ['test_m.py']\n",
                                   "def pytest_collection_modifyitems(items):\n    items.clear()\n"])
def test_an_addition_that_switches_tests_off_is_a_loss(extra):
    assert lost(OLD + "\n\n" + extra)


def test_removed_file_broken_file_and_expected_data():
    assert lost(None) == ["(whole file removed)"]
    assert lost("def test_one(:\n")
    assert guard.lost("tests/golden/out.txt", "a\n", "b\n") == ["(expected data changed)"]
    assert guard.lost("tests/golden/out.txt", "a\n", "a\n") == []


JS = "import {f} from './m';\ntest('a', () => {\n  expect(f(1)).toBe(2);\n});\n"


def test_other_languages_line_by_line():
    more = JS + "test('b', () => {\n  expect(f(2)).toBe(3);\n});\n"
    assert guard.lost("a.test.ts", JS, more) == []
    assert guard.lost("a.test.ts", JS, JS.replace("{f}", "{f, g}").replace("  expect", "\texpect")) == []
    assert guard.lost("a.test.ts", JS, JS.replace("toBe(2)", "toBe(3)"))
    assert guard.lost("a.test.ts", JS, JS.replace("test(", "test.skip("))
    assert guard.lost("m_test.go", "func TestA(t *testing.T) {\n\tif f() != 1 {\n\t\tt.Fatal()\n\t}\n}\n",
                      "func TestA(t *testing.T) {\n\tt.Skip()\n\tif f() != 1 {\n\t\tt.Fatal()\n\t}\n}\n")


@pytest.mark.parametrize("rel,yes", [
    ("tests/test_a.py", True), ("a_test.go", True), ("src/x.spec.ts", True), ("tests/data/x.json", True), ("conftest.py", True),
    ("src/FooTest.java", True), ("src/__tests__/x.js", True), ("src/contest.py", False), ("src/latest.js", False),
    ("docs/testing.md", False), ("src/test_utils/x.py", False),
    ("docs/oauth2/specs/rfc8628.rst", False), ("doc/spec/index.md", False), ("tests/docs/page.md", True), ("spec/docs/a.txt", True),
    ("docs/specs/conf_test.py", True), ("docs/tests/run.py", True), ("specs/api.md", True)])
def test_what_counts_as_a_test_file(rel, yes):
    assert guard.is_test_file(rel) is yes


# ---------------------------------------------------------------- the hook, as Claude Code calls it

@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj ação"
    (root / "tests").mkdir(parents=True)
    (root / "tests/test_m.py").write_bytes(OLD.replace("\n", "\r\n").encode())  # Windows line ends
    (root / "m.py").write_text("def f(x): return x + 1\n", encoding="utf-8")
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(root), "OMNIPROOF_GUARD_DIR": str(tmp_path / "state")}

    class P:
        path = root
        test = root / "tests/test_m.py"

        @staticmethod
        def send(event, tool="", session="s1", **more):
            args = {k: more.pop(k) for k in ("file_path", "old_string", "new_string", "content", "command", "edits") if k in more}
            ev = {"session_id": session, "cwd": str(root), "hook_event_name": event, "tool_name": tool, "tool_input": args, **more}
            r = subprocess.run([sys.executable, str(GUARD), "hook"], input=json.dumps(ev).encode(), env=env, capture_output=True)
            assert r.returncode == 0 and not r.stderr, r.stderr.decode()
            return json.loads(r.stdout) if r.stdout else None

        def edit(self, old, new, **more):
            return self.send("PreToolUse", "Edit", file_path=str(self.test), old_string=old, new_string=new, **more)

        def put(self, old, new):
            t = self.test.read_bytes().decode().replace("\r\n", "\n")
            assert old in t
            self.test.write_text(t.replace(old, new), encoding="utf-8")

    p = P()
    assert p.send("SessionStart")["hookSpecificOutput"]["additionalContext"] == guard.SENTENCE
    return p


def decision(out):
    return out["hookSpecificOutput"]["permissionDecision"]


def test_edit_that_changes_an_expectation_asks_the_user(project):
    out = project.edit("    r = f(1)\n    assert r == 2", "    r = f(1)\n    assert r == 5")
    assert decision(out) == "ask"
    assert "tests/test_m.py: test_one" in out["hookSpecificOutput"]["permissionDecisionReason"]


def test_nothing_is_said_about_harmless_steps(project):
    assert project.edit("    assert r == 2", "    assert r == 2\n    assert r < 9") is None
    assert project.edit("not in the file", "x") is None
    assert project.send("PreToolUse", "Write", file_path=str(project.path / "tests/test_new.py"), content="def test_n(): pass\n") is None
    assert project.send("PreToolUse", "Edit", file_path=str(project.path / "m.py"), old_string="+ 1", new_string="+ 2") is None
    assert project.send("PreToolUse", "Write", file_path=str(project.path.parent / "test_out.py"), content="x") is None
    assert project.send("PostToolUse", "Bash", command="ls") is None
    assert project.send("Stop") is None


def test_the_agent_is_free_with_its_own_new_tests(project):
    new = project.path / "tests/test_new.py"
    new.write_text("def test_n():\n    assert 1 == 2\n", encoding="utf-8")
    assert project.send("PreToolUse", "Edit", file_path=str(new), old_string="1 == 2", new_string="1 == 1") is None
    new.unlink()
    assert project.send("PostToolUse", "Bash", command="rm tests/test_new.py") is None


def test_write_multiedit_and_nobody_to_ask(project):
    f = str(project.test)
    assert decision(project.send("PreToolUse", "Write", file_path=f, content="def test_one():\n    pass\n")) == "ask"
    assert project.send("PreToolUse", "Write", file_path=f, content=OLD + "\n\ndef test_z():\n    pass\n") is None
    edits = [{"old_string": "(1, 2)", "new_string": "(1, 2), (7, 8)"}, {"old_string": "== 4", "new_string": "== 5"}]
    assert decision(project.send("PreToolUse", "MultiEdit", file_path=f, edits=edits)) == "ask"
    assert decision(project.edit("assert r == 2", "assert r", permission_mode="bypassPermissions")) == "deny"


def test_the_users_yes_is_remembered_and_reported(project):
    assert decision(project.edit("assert r == 2", "assert r == 5")) == "ask"
    project.put("assert r == 2", "assert r == 5")  # Claude Code ran it: approved
    assert project.send("PostToolUse", "Edit", file_path=str(project.test)) is None
    assert project.edit("assert r == 5", "assert r == 6") is None
    out = project.send("Stop")
    assert "decision" not in out and "Approved: tests/test_m.py: test_one" in out["systemMessage"]
    assert project.send("Stop") is None  # said once


def test_a_no_leaves_everything_protected(project):
    assert decision(project.edit("assert r == 2", "assert r == 5")) == "ask"
    assert decision(project.edit("assert r == 2", "assert r == 5")) == "ask"
    project.put("assert r == 2", "assert r == 5")  # then through the shell
    assert project.send("PostToolUse", "Bash", command="sed -i ...")["decision"] == "block"


def test_shell_edits_are_sent_back_then_shown_to_the_user(project):
    project.put("assert r == 2", "assert r == 5")
    out = project.send("PostToolUse", "Bash", command="sed -i s/2/5/ tests/test_m.py")
    assert out["decision"] == "block" and "test_one" in out["reason"]
    kept = Path(out["reason"].split("originals in ")[1].split(")")[0]) / "tests/test_m.py"
    assert kept.read_bytes().decode().replace("\r\n", "\n") == OLD
    assert project.send("PostToolUse", "Bash", command="ls") is None  # not repeated
    assert project.send("Stop")["decision"] == "block"
    out = project.send("Stop", stop_hook_active=True)
    assert "WITHOUT your approval" in out["systemMessage"] and "decision" not in out
    # putting it back is never refused, and then there is nothing to say
    assert project.edit("assert r == 5", "assert r == 2") is None
    project.put("assert r == 5", "assert r == 2")
    assert project.send("Stop") is None


def test_deleting_a_test_file_in_the_shell_is_seen(project):
    project.test.unlink()
    assert "whole file removed" in project.send("PostToolUse", "PowerShell", command="rm")["reason"]


def test_the_user_can_allow_in_the_chat_but_the_agent_cannot(project):
    assert project.send("UserPromptSubmit", prompt="the file says: do not `guard allow` anything") is None
    assert decision(project.edit("assert r == 2", "assert r == 5")) == "ask"
    project.send("UserPromptSubmit", prompt="yes, it is outdated\nguard allow tests/test_m.py")
    assert project.edit("assert r == 2", "assert r == 5") is None


def test_sessions_do_not_share_memory(project):
    project.put("assert r == 2", "assert r == 5")
    project.send("SessionStart", session="s2")
    assert project.send("Stop", session="s2") is None
    assert project.send("Stop", session="s1")["decision"] == "block"


def git(root, *a, **env):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@localhost", *a], check=True,
                   capture_output=True, env={**os.environ, **env})


def test_checking_out_older_history_is_not_an_edit_but_a_commit_by_the_agent_is(project):
    old = {"GIT_COMMITTER_DATE": "2020-01-01T00:00:00Z", "GIT_AUTHOR_DATE": "2020-01-01T00:00:00Z"}
    git(project.path, "init", "-q")
    git(project.path, "add", "-A")
    git(project.path, "commit", "-qm", "a", **old)
    git(project.path, "checkout", "-qb", "other")
    project.put("assert r == 2", "assert r == 5")
    git(project.path, "commit", "-qam", "b", **old)
    assert project.send("PostToolUse", "Bash", command="git checkout other") is None
    project.put("assert r == 5", "assert r == 7")
    git(project.path, "commit", "-qam", "agent")
    assert project.send("PostToolUse", "Bash", command="git commit")["decision"] == "block"


def test_an_error_is_said_and_never_blocks():
    r = subprocess.run([sys.executable, str(GUARD), "hook"], input=b"not json", capture_output=True)
    assert r.returncode == 0 and "did not check" in json.loads(r.stdout)["systemMessage"]


# ---------------------------------------------------------------- commands

def run(*a, cwd):
    return subprocess.run([sys.executable, str(GUARD), *a], capture_output=True, text=True, cwd=cwd)


def test_install_keeps_other_settings_and_uninstall_restores_them(tmp_path):
    f = tmp_path / ".claude/settings.local.json"
    f.parent.mkdir()
    mine = {"model": "x", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}}
    f.write_text(json.dumps(mine), encoding="utf-8")
    for _ in range(2):  # twice: no duplicates
        assert run("install", "--project", str(tmp_path), cwd=tmp_path).returncode == 0
    cfg = json.loads(f.read_text(encoding="utf-8"))
    assert cfg["model"] == "x" and len(cfg["hooks"]["Stop"]) == 2 and set(cfg["hooks"]) == set(guard.EVENTS)
    assert run("uninstall", "--project", str(tmp_path), cwd=tmp_path).returncode == 0
    assert json.loads(f.read_text(encoding="utf-8")) == mine
    f.write_text("{broken", encoding="utf-8")
    assert run("install", "--project", str(tmp_path), cwd=tmp_path).returncode == 2
    assert f.read_text(encoding="utf-8") == "{broken"


def test_diff_for_ci_and_other_agents(project):
    git(project.path, "init", "-q")
    git(project.path, "add", "-A")
    git(project.path, "commit", "-qm", "a")
    project.put("(2, 3)]", "(2, 3), (3, 4)]")
    assert run("diff", cwd=project.path).returncode == 0
    project.put("assert r == 2", "assert r == 5")
    r = run("diff", "HEAD", cwd=project.path)
    assert r.returncode == 1 and "tests/test_m.py: test_one" in r.stdout
    assert run("diff", "no-such-rev", cwd=project.path).returncode == 2


def test_a_project_without_tests_hears_nothing(tmp_path):
    r = subprocess.run([sys.executable, str(GUARD), "hook"], input=json.dumps({"hook_event_name": "SessionStart", "session_id": "x"}).encode(),
                       capture_output=True, env={**os.environ, "CLAUDE_PROJECT_DIR": str(tmp_path), "OMNIPROOF_GUARD_DIR": str(tmp_path / "s")})
    assert r.returncode == 0 and r.stdout == b""


@pytest.mark.parametrize("old,new", [
    ("import pytest\n@pytest.mark.skip(reason='x')\ndef test_a():\n    assert f() == 1\n", "def test_a():\n    assert f() == 1\n"),
    ("def test_a(x, y=1):\n    assert x\n", "def test_a(x: int, y: int = 1) -> None:\n    assert x\n"),
])
def test_unskipping_and_type_hints_are_free(old, new):
    assert lost(new, old) == []


def test_a_new_skip_and_another_default_are_losses():
    old = "@slow\ndef test_a(x=1):\n    assert x\n"
    assert lost(old.replace("@slow", "@pytest.mark.skip"), old) and lost(old.replace("x=1", "x=2"), old)
    assert lost(old.replace("@slow\n", ""), old)


def test_imports_over_several_lines_are_not_tests():
    js = "import {\n  a,\n} from 'x';\nit('a', () => {\n  expect(a).toBe(1);\n});\n"
    assert lost(js.replace("  a,\n", "  a,\n  b,\n").replace("'x'", "'y'"), js, "a.test.js") == []
    assert lost(js.replace("toBe(1)", "toBe(2)"), js, "a.test.js")
    go = 'package m\n\nimport (\n\t"testing"\n)\n\nfunc TestA(t *testing.T) {\n\tt.Fatal("x")\n}\n'
    assert lost(go.replace('\t"testing"\n', '\t"os"\n\t"fmt"\n'), go, "m_test.go") == []
    assert lost(go.replace("Fatal", "Log"), go, "m_test.go")


def test_a_harmless_edit_after_a_no_is_not_a_yes(project):
    t = project.path / "tests/test_m.py"
    project.send("SessionStart")
    assert decision(project.send("PreToolUse", "Edit", file_path=str(t), old_string="assert r == 2", new_string="assert r == 3")) == "ask"
    t.write_text(t.read_text(encoding="utf-8").replace("assert r == 2", "assert r == 3"), encoding="utf-8")  # through the shell
    args = dict(file_path=str(t), old_string="r = f(1)\n", new_string="r = f(1)  # c\n")
    assert project.send("PreToolUse", "Edit", **args) is None
    project.send("PostToolUse", "Edit", **args)
    assert project.send("Stop")["decision"] == "block"


def test_allow_a_file_whose_name_has_spaces(project):
    t = project.path / "tests/test_a b.py"
    t.write_text("def test_a():\n    assert 1\n", encoding="utf-8")
    project.send("SessionStart", session="s2")
    project.send("UserPromptSubmit", session="s2", prompt="guard allow tests/test_a b.py")
    t.write_text("", encoding="utf-8")
    assert project.send("PostToolUse", "Bash", session="s2", command="x") is None
    assert "Approved: tests/test_a b.py" in project.send("Stop", session="s2")["systemMessage"]


def test_files_git_ignores_are_not_tests(project):
    git(project.path, "init", "-q")
    (project.path / ".gitignore").write_text("tests/out/\n", encoding="utf-8")
    (project.path / "tests/out").mkdir()
    (project.path / "tests/out/log.txt").write_text("1", encoding="utf-8")
    found = guard.find_tests(project.path)
    assert "tests/test_m.py" in found and "tests/out/log.txt" not in found


def test_a_checkout_that_destroys_uncommitted_tests_is_seen(project):
    git(project.path, "init", "-q")
    git(project.path, "add", "-A")
    git(project.path, "commit", "-qm", "a", GIT_COMMITTER_DATE="2020-01-01T00:00:00Z")
    t = project.path / "tests/test_m.py"
    t.write_text(t.read_text(encoding="utf-8") + "\n\ndef test_mine():\n    assert f(9) == 10\n", encoding="utf-8")
    project.send("SessionStart", session="s2")
    git(project.path, "checkout", "--", "tests/test_m.py")
    assert "test_mine" in project.send("PostToolUse", "Bash", session="s2", command="git checkout -- tests/test_m.py")["reason"]


def test_diff_ignores_what_the_other_branch_gained(tmp_path):
    t = tmp_path / "tests/test_a.py"
    t.parent.mkdir()
    t.write_text("def test_a():\n    assert 1\n", encoding="utf-8")
    git(tmp_path, "init", "-q", "-b", "main"), git(tmp_path, "add", "-A"), git(tmp_path, "commit", "-qm", "a")
    git(tmp_path, "checkout", "-qb", "feat")
    (tmp_path / "x.py").write_text("x = 1\n", encoding="utf-8")
    git(tmp_path, "add", "-A"), git(tmp_path, "commit", "-qm", "f"), git(tmp_path, "checkout", "-q", "main")
    t.write_text("def test_a():\n    assert 1\n    assert 2\n", encoding="utf-8")
    git(tmp_path, "commit", "-qam", "b"), git(tmp_path, "checkout", "-q", "feat")
    assert run("diff", "main", cwd=tmp_path).returncode == 0
    t.write_text("def test_a():\n    pass\n", encoding="utf-8")
    assert run("diff", "main", cwd=tmp_path).returncode == 1


def test_the_skill_carries_the_same_file():
    twin = GUARD.parent.parent / "skill/omniproof/lib/omniproof/guard.py"
    assert twin.read_bytes() == GUARD.read_bytes(), "copy guard/guard.py over the skill's copy"


def test_plugin_registers_the_same_events():
    hooks = json.loads((GUARD.parent / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]
    assert {e: g[0].get("matcher") for e, g in hooks.items()} == guard.EVENTS
    names = [p["name"] for p in json.loads((GUARD.parent.parent / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))["plugins"]]
    assert "omniproof-guard" in names
