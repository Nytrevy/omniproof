"""Verifier registry: built-ins + plugin files declared in the config."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from ..security import PolicyError, confine
from .base import CheckResult, Verifier, VerifyContext  # noqa: F401
from .calc import CalcVerifier
from .code import CodeVerifier
from .document import DocumentVerifier
from .research import ResearchVerifier
from .security_checks import SecurityVerifier
from .skill import SkillVerifier

BUILTINS = (CodeVerifier, CalcVerifier, ResearchVerifier, DocumentVerifier, SkillVerifier, SecurityVerifier)
SKILL_DIR = Path(__file__).resolve().parents[3]  # .../skill/omniproof


def load_plugin(path: Path) -> list[Verifier]:
    spec = importlib.util.spec_from_file_location(f"omniproof_plugin_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    found = getattr(mod, "VERIFIERS", None)
    if not isinstance(found, (list, tuple)) or not all(isinstance(v, Verifier) for v in found):
        raise ValueError(f"plugin {path} must define VERIFIERS = [Verifier instances]")
    return list(found)


def plugin_path(root: Path, entry) -> Path:
    """A plugin from the project (`tools/my_plugin.py`) or shipped with the skill (`csv_schema`).

    Plugins may only come from the project itself or the skill's plugins/ folder."""
    if not isinstance(entry, str) or not entry.strip():
        raise ValueError(f"plugin entries must be file paths or names, got {entry!r}")
    name = entry if entry.endswith(".py") else entry + ".py"
    bundled = SKILL_DIR / "plugins" / name
    if "/" not in entry.replace("\\", "/") and bundled.is_file() and not (Path(root) / entry).is_file():
        return bundled
    try:
        path = confine(root, entry, (SKILL_DIR / "plugins",))
    except PolicyError:
        raise PolicyError(f"plugin {entry} is outside the project and the skill's plugins/ folder")
    if not path.is_file():
        shipped = sorted(f.stem for f in (SKILL_DIR / "plugins").glob("*.py"))
        raise FileNotFoundError(f"plugin {entry} not found in the project; plugins shipped with the skill: {shipped}")
    return path


def registry(config: dict, root: Path) -> dict[str, Verifier]:
    reg = {cls.name: cls() for cls in BUILTINS}
    for entry in config.get("plugins", []) or []:
        path = plugin_path(root, entry)
        for v in load_plugin(path):
            if v.name in reg:
                raise ValueError(f"plugin verifier name '{v.name}' collides with an existing verifier")
            reg[v.name] = v
    return reg


def check_type_map(reg: dict[str, Verifier]) -> dict[str, set]:
    return {n: set(v.check_types()) for n, v in reg.items()}
