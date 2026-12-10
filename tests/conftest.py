from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skill" / "omniproof"
sys.path.insert(0, str(SKILL / "lib"))

from omniproof.config import load_config  # noqa: E402
from omniproof.engine import Workspace  # noqa: E402
from omniproof.security import SafeRunner  # noqa: E402
from omniproof.verifiers.base import VerifyContext  # noqa: E402


def write_files(root: Path, files: dict):
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if content is None:
            if p.exists():
                p.unlink()
        else:
            p.write_text(content, encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    """Factory: project(files, contract=None, config=None) -> Workspace."""
    def make(files: dict, contract: dict | None = None, config: dict | None = None):
        write_files(tmp_path, files)
        if config is not None:
            (tmp_path / ".omniproof").mkdir(exist_ok=True)
            (tmp_path / ".omniproof" / "config.json").write_text(json.dumps(config), encoding="utf-8")
        if contract is not None:
            (tmp_path / ".omniproof").mkdir(exist_ok=True)
            (tmp_path / ".omniproof" / "contract.json").write_text(json.dumps(contract), encoding="utf-8")
        return Workspace(tmp_path)
    return make


@pytest.fixture
def ctx(tmp_path):
    cfg = load_config(tmp_path)
    return VerifyContext(tmp_path, SafeRunner(tmp_path, cfg), cfg)


def contract(reqs, claims=None, category="software", task="test task"):
    return {"schema": "omniproof/contract@1", "task": task, "category": category,
            "requirements": reqs, "claims": claims or {}}


ADD_PY = "def add(a, b):\n    return a + b\n\n\ndef is_adult(age):\n    return age >= 18\n"
STRONG_TESTS = ("from calc import add, is_adult\n\n"
                "def test_add():\n    assert add(2, 3) == 5\n    assert add(-1, 1) == 0\n\n"
                "def test_adult():\n    assert is_adult(18) is True\n    assert is_adult(17) is False\n    assert is_adult(30) is True\n")
WEAK_TESTS = "from calc import add, is_adult\n\ndef test_smoke():\n    add(1, 1)\n    is_adult(20)\n"
