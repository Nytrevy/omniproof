"""The commands in the two hooks.json files, run as Claude Code runs them: sh -c, or PowerShell on Windows without Git Bash."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_installers import POWERSHELL, _bash  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SHELLS = [s for s, there in (("sh", _bash()), ("powershell", os.name == "nt" and POWERSHELL)) if there]


def commands(path):
    hooks = json.loads((REPO / path).read_text(encoding="utf-8"))["hooks"]
    return {event: h["command"] for event, groups in hooks.items() for g in groups for h in g["hooks"]}


def run(shell, command, event="", inline=False, **env):
    if inline:  # the folder pasted into the command as text, before any shell parses it
        command = command.replace("${CLAUDE_PLUGIN_ROOT}", env["CLAUDE_PLUGIN_ROOT"])
    if shell == "sh":
        argv = ["sh" if os.name != "nt" else _bash(), "-c", command]
    else:  # Claude Code rewrites the placeholder for PowerShell
        argv = [POWERSHELL, "-NoProfile", "-Command", command.replace("${CLAUDE_PLUGIN_ROOT}", "${env:CLAUDE_PLUGIN_ROOT}")]
    return subprocess.run(argv, input=event, env={**os.environ, **env}, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)


@pytest.mark.parametrize("shell", SHELLS)
def test_the_reminder_prints_one_plain_line(shell):
    out = run(shell, commands("hooks/hooks.json")["SessionStart"])
    assert out.returncode == 0 and not out.stderr, out.stderr
    assert out.stdout.strip().startswith("Before you write code") and len(out.stdout.strip().splitlines()) == 1


def start_guard(shell, tmp_path, folder, change=lambda command: command, inline=False):
    plugin, project = tmp_path / folder / "guard", tmp_path / "project"
    shutil.copytree(REPO / "guard", plugin, ignore=shutil.ignore_patterns("__pycache__"))
    (project / "tests").mkdir(parents=True)
    (project / "tests/test_a.py").write_text("def test_a():\n    assert 1 == 1\n", encoding="utf-8")
    event = {"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(project), "source": "startup"}
    out = run(shell, change(commands("guard/hooks/hooks.json")["SessionStart"]), json.dumps(event), inline,
              CLAUDE_PLUGIN_ROOT=str(plugin), OMNIPROOF_GUARD_DIR=str(tmp_path / "state"))
    assert out.returncode == 0, out.stderr
    assert "existing tests" in json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]  # nothing else on stdout


@pytest.mark.parametrize("inline", [False, True], ids=["variable", "text"])
@pytest.mark.parametrize("folder", ["plugin", "Joao Silva", "D'Avila (x) & y"])
@pytest.mark.parametrize("shell", SHELLS)
def test_the_guard_starts_in_either_shell(shell, folder, inline, tmp_path):
    """A Windows profile can be called C:/Users/Joao Silva. Claude Code hands the folder over as a variable; pasted in as text it must work too."""
    start_guard(shell, tmp_path, folder, inline=inline)


@pytest.mark.skipif("powershell" not in SHELLS or not shutil.which("py"), reason="needs PowerShell and the py launcher")
def test_the_guard_starts_through_the_py_launcher(tmp_path):
    def without_python(command):
        assert command.count("Get-Command python ") == 1
        return command.replace("Get-Command python ", "Get-Command no-such-python ")
    start_guard("powershell", tmp_path, "Joao Silva", without_python)


def test_every_guard_event_runs_the_same_command():
    assert len(set(commands("guard/hooks/hooks.json").values())) == 1


def test_sync_guard_checks_without_writing_and_then_repairs(tmp_path):
    for f in ("tools/sync_guard.py", "guard/guard.py", "skill/omniproof/lib/omniproof/guard.py"):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / f, tmp_path / f)
    source, copy = tmp_path / "guard/guard.py", tmp_path / "skill/omniproof/lib/omniproof/guard.py"

    def sync(*args):
        return subprocess.run([sys.executable, str(tmp_path / "tools/sync_guard.py"), *args], capture_output=True, text=True).returncode
    assert sync("--check") == 0
    source.write_bytes(source.read_bytes() + b"# new\n")
    before = copy.read_bytes()
    assert sync("--check") == 1 and copy.read_bytes() == before
    assert sync() == 0 and copy.read_bytes() == source.read_bytes() and sync("--check") == 0
