"""install.sh and install.ps1, run for real into temporary folders. HOME is always a temporary folder too."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
FOLDERS = {"claude": ".claude/skills", "agents": ".agents/skills", "gemini": ".agents/skills", "cursor": ".cursor/skills"}
VERSION = re.search(r'__version__ = "(.+?)"', (REPO / "skill/omniproof/lib/omniproof/__init__.py").read_text(encoding="utf-8")).group(1)
MEMO = {"claude": "CLAUDE.md", "agents": "AGENTS.md", "gemini": "GEMINI.md", "cursor": "AGENTS.md"}


def _bash():
    """Git Bash on Windows (System32's bash.exe is WSL, which sees other paths)."""
    if os.name != "nt":
        return shutil.which("bash")
    git = shutil.which("git")
    found = [p for up in (Path(git).resolve().parents if git else []) for p in (up / "bin/bash.exe", up / "usr/bin/bash.exe") if p.exists()]
    return str(found[0]) if found else None


POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")
SHELLS = [s for s, there in (("sh", _bash()), ("ps1", os.name == "nt" and POWERSHELL)) if there]  # install.ps1 is for Windows


class Installer:
    def __init__(self, kind, tmp):
        self.kind, self.home, self.project = kind, tmp / "home", tmp / "my project"
        self.home.mkdir()
        self.project.mkdir()
        self.env = {**os.environ, "HOME": self.home.as_posix() if kind == "sh" else str(self.home), "USERPROFILE": str(self.home)}
        self.env.pop("FORCE", None)
        self.tmp = tmp

    def without_python(self):
        """Every Python on PATH fails, as the Microsoft Store placeholder does."""
        fake = self.tmp / "fake"
        fake.mkdir()
        for name in ("python", "python3", "py"):
            with open(fake / name, "w", encoding="utf-8", newline="\n") as f:
                f.write("#!/bin/sh\necho 'Python was not found' >&2\nexit 9\n")
            (fake / name).chmod(0o755)
            (fake / f"{name}.cmd").write_text("@echo Python was not found 1>&2\n@exit /b 9\n", encoding="utf-8")
        self.env["PATH"] = str(fake) + os.pathsep + self.env["PATH"]

    def __call__(self, project=None, target=None, skill_only=False, force=False):
        if self.kind == "sh":
            cmd = [_bash(), (REPO / "install.sh").as_posix()]
            cmd += [project.as_posix()] if project else []
            cmd += ["--target", target] if target else []
            cmd += ["--skill-only"] if skill_only else []
            env = {**self.env, **({"FORCE": "1"} if force else {})}
        else:
            cmd = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(REPO / "install.ps1")]
            cmd += ["-Project", str(project)] if project else []
            cmd += ["-Target", target] if target else []
            cmd += (["-SkillOnly"] if skill_only else []) + (["-Force"] if force else [])
            env = self.env
        return subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


@pytest.fixture(params=SHELLS)
def install(request, tmp_path):
    return Installer(request.param, tmp_path)


def files(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts)


def test_the_old_call_still_installs_everything_and_never_overwrites(install):
    out = install(install.project)
    dest = install.project / ".claude/skills/omniproof"
    assert out.returncode == 0, out.stdout + out.stderr
    assert files(dest) == files(REPO / "skill/omniproof")
    assert VERSION in out.stdout and "CLAUDE.md" in out.stdout and "warning" not in out.stdout
    (dest / "mine.txt").write_text("x", encoding="utf-8")
    again = install(install.project)
    assert again.returncode == 1 and "already exists" in again.stdout and (dest / "mine.txt").exists()
    assert install(install.project, force=True).returncode == 0 and not (dest / "mine.txt").exists()


def test_without_python_the_skill_is_installed_with_a_warning(install):
    install.without_python()
    out = install(install.project)
    assert out.returncode == 0, out.stdout + out.stderr
    assert files(install.project / ".claude/skills/omniproof") == files(REPO / "skill/omniproof")
    assert "warning: no Python 3.9" in out.stdout and "only proof mode needs it" in out.stdout


def test_skill_only_copies_one_file_and_does_not_mention_python(install):
    install.without_python()
    out = install(install.project, skill_only=True)
    assert out.returncode == 0, out.stdout + out.stderr
    dest = install.project / ".claude/skills/omniproof"
    assert files(dest) == ["SKILL.md"] and "Python" not in out.stdout
    assert (dest / "SKILL.md").read_bytes() == (REPO / "skill/omniproof/SKILL.md").read_bytes()


@pytest.mark.parametrize("target", FOLDERS)
def test_target_picks_the_folder_and_the_file_for_the_reminder(install, target):
    out = install(install.project, target=target, skill_only=True)
    assert out.returncode == 0, out.stdout + out.stderr
    assert (install.project / FOLDERS[target] / "omniproof/SKILL.md").exists()
    assert MEMO[target] in out.stdout and ("/reload-skills" in out.stdout) is (target == "claude")
    assert install(target=target, skill_only=True).returncode == 0  # personal
    assert (install.home / FOLDERS[target] / "omniproof/SKILL.md").exists()


def test_bad_arguments_install_nothing(install):
    out = install(install.project, target="vim")
    assert out.returncode == 1 and "claude, agents, cursor or gemini" in out.stdout
    assert install(install.project / "missing").returncode == 1
    assert not files(install.project) and not list(install.home.rglob("SKILL.md"))


@pytest.mark.skipif("sh" not in SHELLS, reason="no bash")
@pytest.mark.parametrize("args", [["--skil-only"], ["--target"], ["a", "b"]])
def test_install_sh_refuses_what_it_does_not_understand(tmp_path, args):
    out = subprocess.run([_bash(), (REPO / "install.sh").as_posix(), *args], cwd=tmp_path, env={**os.environ, "HOME": tmp_path.as_posix()},
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 1 and "error:" in out.stdout and not list(tmp_path.iterdir())


def test_replacing_a_linked_installation_removes_the_link_not_the_folder_behind_it(install):
    """People who work on a skill often link it. FORCE must not empty their working copy."""
    real, dest = install.tmp / "real", install.project / ".claude/skills/omniproof"
    real.mkdir()
    (real / "mine.txt").write_text("keep", encoding="utf-8")
    dest.parent.mkdir(parents=True)
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(real), str(dest))
    else:
        dest.symlink_to(real, target_is_directory=True)
    out = install(install.project, force=True)
    assert out.returncode == 0, out.stdout + out.stderr
    assert files(real) == ["mine.txt"]
    assert files(dest) == files(REPO / "skill/omniproof")
