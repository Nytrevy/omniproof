"""Verifier plugin interface.

A verifier exposes check types as methods named `check_<type>(self, args, ctx) -> CheckResult`.
The first docstring line of each method documents the check. Verifiers must:
  * observe the work themselves (never read the agent's verdict),
  * return `unverifiable` when they cannot decide (never invent a pass),
  * report the files they inspected (path -> sha256) so stale evidence can be detected.
"""
from __future__ import annotations

import glob as _glob
from dataclasses import dataclass, field
from pathlib import Path

from ..security import SafeRunner, confine
from ..util import sha256_file

PASS, FAIL, ERROR, UNVERIFIABLE = "pass", "fail", "error", "unverifiable"
STATUSES = (PASS, FAIL, ERROR, UNVERIFIABLE)


@dataclass
class CheckResult:
    status: str
    summary: str
    data: dict = field(default_factory=dict)
    files: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"invalid status {self.status}")


class ArgError(Exception):
    """Bad or missing check arguments (reported as status=error)."""


@dataclass
class VerifyContext:
    root: Path
    runner: SafeRunner
    config: dict
    extra_roots: tuple = ()

    def path(self, rel) -> Path:
        return confine(self.root, rel, self.extra_roots)

    def rel(self, p: Path) -> str:
        try:
            return Path(p).resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return str(p)

    def expand(self, patterns) -> list[Path]:
        if isinstance(patterns, str):
            patterns = [patterns]
        out = []
        for pat in patterns or []:
            base = self.path(".")
            matches = sorted(_glob.glob(str(base / pat), recursive=True)) if any(ch in pat for ch in "*?[") else [str(base / pat)]
            for m in matches:
                p = self.path(m)
                if p.is_file() and p not in out:
                    out.append(p)
        return out

    def fingerprint(self, paths) -> dict:
        fp = {}
        for p in paths:
            p = Path(p)
            if p.is_file():
                fp[self.rel(p)] = sha256_file(p)
        return fp


def need(args: dict, *keys):
    missing = [k for k in keys if k not in args or args[k] in (None, "")]
    if missing:
        raise ArgError("missing argument(s): " + ", ".join(missing))
    return [args[k] for k in keys]


class Verifier:
    name: str = ""
    categories: tuple = ()
    description: str = ""

    def check_types(self) -> dict[str, str]:
        out = {}
        for attr in dir(self):
            if attr.startswith("check_") and attr != "check_types" and callable(getattr(self, attr)):
                doc = (getattr(self, attr).__doc__ or "").strip().splitlines()
                out[attr[len("check_"):]] = doc[0] if doc else ""
        return out

    def run(self, check_type: str, args: dict, ctx: VerifyContext) -> CheckResult:
        fn = getattr(self, f"check_{check_type}", None)
        if fn is None or check_type == "types":
            return CheckResult(ERROR, f"verifier '{self.name}' has no check type '{check_type}'")
        return fn(args or {}, ctx)
