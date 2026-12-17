"""Verifier plugin interface.

A verifier exposes check types as methods named `check_<type>(self, args, ctx) -> CheckResult`.
The first docstring line of each method documents the check. Verifiers must:
  * observe the work themselves (never read the agent's verdict),
  * return `unverifiable` when they cannot decide (never invent a pass),
  * report the files they inspected (path -> sha256) so stale evidence can be detected.

Error contract (enforced by `Verifier.run`, so every verifier and plugin behaves the same):
  * bad or missing arguments      -> raise ArgError          -> status `error`, "bad arguments: ..."
  * path outside the project, etc. -> PolicyError            -> status `error`, data.policy = true
  * input larger than the limit    -> InputTooLarge          -> status `unverifiable`
  * any other exception            -> status `error`, "verifier crashed: ..." (never hidden, never a pass)
  * a return value that is not a CheckResult -> status `error`
"""
from __future__ import annotations

import glob as _glob
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..security import PolicyError, SafeRunner, confine
from ..util import InputTooLarge, read_text, sha256_file

PASS, FAIL, ERROR, UNVERIFIABLE = "pass", "fail", "error", "unverifiable"
STATUSES = (PASS, FAIL, ERROR, UNVERIFIABLE)
MAX_SUMMARY = 2000


@dataclass
class CheckResult:
    status: str
    summary: str
    data: dict = field(default_factory=dict)
    files: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"invalid status {self.status}")
        self.summary = str(self.summary)[:MAX_SUMMARY]
        if not isinstance(self.data, dict):
            self.data = {"value": self.data}
        if not isinstance(self.files, dict):
            self.files = {}


class ArgError(Exception):
    """Bad or missing check arguments (reported as status=error)."""


@dataclass
class VerifyContext:
    root: Path
    runner: SafeRunner
    config: dict
    extra_roots: tuple = ()
    baseline_cases: dict | None = None   # per-test outcomes before the work (test id -> status), when known
    baseline_tests: dict | None = None   # the suite's result in the baseline snapshot (counts, cases, notes)
    regression: dict | None = None       # this run's regression comparison (None before the work: `start`)

    def path(self, rel) -> Path:
        return confine(self.root, rel, self.extra_roots)

    def rel(self, p: Path) -> str:
        try:
            return Path(p).resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return str(p)

    @property
    def max_read_bytes(self) -> int:
        return int((self.config.get("limits") or {}).get("max_read_bytes", 5_000_000))

    def read(self, p: Path) -> str:
        """Full text of a file, or InputTooLarge (never a silently truncated copy)."""
        return read_text(p, self.max_read_bytes, strict=True)

    def read_file(self, rel):
        """(path, text) for a project file, or (None, None) if it does not exist."""
        p = self.path(rel)
        if not p.is_file():
            return None, None
        return p, self.read(p)

    def expand(self, patterns) -> list[Path]:
        if isinstance(patterns, str):
            patterns = [patterns]
        if not isinstance(patterns, (list, tuple)) or not all(isinstance(x, str) for x in patterns):
            raise ArgError("paths must be a string or a list of strings (globs allowed)")
        out = []
        base = self.path(".")
        for pat in patterns:
            if any(ch in pat for ch in "*?["):
                matches = sorted(_glob.glob(str(base / pat), recursive=True))
            else:
                matches = [str(base / pat)]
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


# ----------------------------------------------------------------------------- argument helpers
def need(args: dict, *keys):
    missing = [k for k in keys if k not in args or args[k] in (None, "", [])]
    if missing:
        raise ArgError("missing argument(s): " + ", ".join(missing))
    return [args[k] for k in keys]


def str_list(args: dict, key: str, default=None, required: bool = False) -> list:
    """A list of strings (a single string is accepted and wrapped)."""
    v = args.get(key, default)
    if v is None:
        if required:
            raise ArgError(f"missing argument: {key}")
        return []
    if isinstance(v, str):
        v = [v]
    if not isinstance(v, (list, tuple)) or not all(isinstance(x, str) for x in v):
        raise ArgError(f"{key} must be a list of strings")
    if required and not v:
        raise ArgError(f"{key} must not be empty")
    return list(v)


def opt_int(args: dict, key: str, default=None, minimum=None):
    v = args.get(key, default)
    if v is None:
        return None
    if isinstance(v, bool):
        raise ArgError(f"{key} must be an integer")
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ArgError(f"{key} must be an integer, got {v!r}") from None
    if f != int(f):
        raise ArgError(f"{key} must be an integer, got {v!r}")
    n = int(f)
    if minimum is not None and n < minimum:
        raise ArgError(f"{key} must be >= {minimum}, got {n}")
    return n


def opt_float(args: dict, key: str, default=None, minimum=None):
    v = args.get(key, default)
    if v is None:
        return None
    if isinstance(v, bool):
        raise ArgError(f"{key} must be a number")
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ArgError(f"{key} must be a number, got {v!r}") from None
    if minimum is not None and f < minimum:
        raise ArgError(f"{key} must be >= {minimum}, got {f}")
    return f


class Verifier:
    name: str = ""
    categories: tuple = ()
    description: str = ""
    # "observed": the verifier inspected the work itself (can prove). "inferred": an opinion, such as a model's
    # judgement; shown in the report, never counted as proof.
    evidence_kind: str = "observed"

    def check_types(self) -> dict[str, str]:
        out = {}
        for attr in dir(self):
            if attr.startswith("check_") and attr != "check_types" and callable(getattr(self, attr)):
                doc = (getattr(self, attr).__doc__ or "").strip().splitlines()
                out[attr[len("check_"):]] = doc[0] if doc else ""
        return out

    def run(self, check_type: str, args: dict, ctx: VerifyContext) -> CheckResult:
        """Run one check with the uniform error contract described in the module docstring."""
        fn = getattr(self, f"check_{check_type}", None) if isinstance(check_type, str) else None
        if fn is None or check_type == "types" or not callable(fn):
            return CheckResult(ERROR, f"verifier '{self.name}' has no check type {check_type!r}")
        if args is None:
            args = {}
        if not isinstance(args, dict):
            return CheckResult(ERROR, "bad arguments: 'args' must be an object")
        t0 = time.perf_counter()
        try:
            res = fn(args, ctx)
        except ArgError as e:
            res = CheckResult(ERROR, f"bad arguments: {e}")
        except PolicyError as e:
            res = CheckResult(ERROR, f"refused by security policy: {e}", {"policy": True})
        except InputTooLarge as e:
            res = CheckResult(UNVERIFIABLE, f"input too large to verify completely: {e}")
        except Exception as e:  # noqa: BLE001 - every crash is evidence, never hidden
            res = CheckResult(ERROR, f"verifier crashed: {type(e).__name__}: {e}")
        if not isinstance(res, CheckResult):
            res = CheckResult(ERROR, f"verifier '{self.name}.{check_type}' returned {type(res).__name__}, not CheckResult")
        res.data.setdefault("duration_s", round(time.perf_counter() - t0, 3))
        return res
