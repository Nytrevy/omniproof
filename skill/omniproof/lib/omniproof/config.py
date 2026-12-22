"""Configuration: defaults in code, optional override file (YAML if PyYAML is present, else JSON)."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

# environment variables a project config may not override: they decide which interpreter, libraries or startup code run
PROTECTED_ENV = {"PATH", "PATHEXT", "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONSAFEPATH", "PYTHONPYCACHEPREFIX", "NODE_OPTIONS",
                 "NODE_PATH", "BASH_ENV", "ENV", "COMSPEC", "SHELL", "HOME", "USERPROFILE", "SYSTEMROOT", "OMNIPROOF_VERIFYING"}

DEFAULTS: dict = {
    "limits": {
        "max_verify_runs": 8,          # budget of `omniproof run` per contract (anti infinite fix loops)
        "max_step_attempts": 3,        # per plan step before escalating to the user
        "command_timeout_s": 300,
        "max_memory_mb": 0,            # per command and its children, Windows only; 0 = a quarter of the RAM
        "max_output_bytes": 200_000,
        "max_file_bytes_hashed": 20_000_000,
        "max_read_bytes": 5_000_000,   # files larger than this are `unverifiable`, never checked truncated
    },
    "runner": {
        "allowed_executables": [
            "python", "python3", "py", "pytest", "node", "npm", "pnpm", "yarn", "deno", "bun",
            "go", "cargo", "java", "mvn", "gradle", "dotnet", "make", "git", "ruff", "mypy",
            "flake8", "black", "eslint", "tsc", "jest", "vitest", "php", "ruby", "bundle", "rake",
        ],
        "git_readonly_subcommands": ["status", "diff", "log", "show", "rev-parse", "ls-files", "blame"],
        "extra_deny_patterns": [],
    },
    "workspace": {
        "ignore": [".git", ".omniproof", "node_modules", "__pycache__", ".venv", "venv", "env",
                   ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "build", ".tox", ".idea", ".vscode", ".hypothesis", ".nox", "htmlcov",
                   ".coverage", ".eggs", ".ipynb_checkpoints"],
    },
    "regression": {
        "command": None,               # e.g. ["python", "-m", "pytest", "-q"]
        "auto": True,                  # no command + Python test files + pytest installed -> run pytest
        "timeout_s": 900,              # the whole suite may need longer than one check (limits.command_timeout_s)
        "fail_fast": True,             # `run`: skip the suite while a mandatory check is failing (cannot be VERIFIED)
        "select": "all",               # all | affected (only test files that import the changed code; pytest)
        "junit_xml": None,             # non-pytest runners: path/glob(s) of the JUnit XML they write
        "env": {},                     # extra environment for the command; "{junit}" = a temp report path
        "strict_api": False,           # removed public Python symbols block VERIFIED when True
    },
    "network": {
        "link_check": False,           # research.citations may check that remote links exist (sends requests!)
        "max_links": 20,
        "timeout_s": 8,
    },
    "audit": {
        "mutation_probe": "auto",      # auto | off
        "lost_behaviour": True,        # old vs new code on variations of examples the request says to keep
        "mutation_max_mutants": 6,
        "mutation_min_kill_ratio": 0.5,      # below: blocking (on CHANGED lines only, see docs/BENCHMARK.md)
        "mutation_warn_kill_ratio": 0.8,     # below: warning (equivalent mutants make 100% unreachable)
        "mutation_workers": 3,         # mutants tested at the same time, each in its own copy (1 = one by one)
        "mutation_max_files": 2,
        "injection_scan": True,
        "structural_only_is_blocking": True,
    },
    "plugins": [],                     # paths (inside the project or the skill) to verifier plugin files
}

CONFIG_NAMES = (".omniproof/config.yaml", ".omniproof/config.yml", ".omniproof/config.json",
                "omniproof.yaml", "omniproof.yml", "omniproof.json")


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_file(path: Path) -> dict:
    text = Path(path).read_text(encoding="utf-8-sig")
    if path.suffix in (".yaml", ".yml"):
        try:
            import yaml  # optional dependency
        except ImportError as exc:  # pragma: no cover - depends on environment
            raise RuntimeError(f"{path} is YAML but PyYAML is not installed; use a .json config instead") from exc
        data = yaml.safe_load(text) or {}
    else:
        try:
            data = json.loads(text or "{}")
        except json.JSONDecodeError as e:
            raise ValueError(f"{path}: invalid JSON ({e.msg} at line {e.lineno})") from None
    if not isinstance(data, dict):
        raise ValueError(f"config {path} must be a mapping")
    return data


def validate_config(cfg: dict) -> dict:
    """Coerce and check the values the engine relies on; raise ValueError with the offending key."""
    for k, v in list(cfg.get("limits", {}).items()):
        if isinstance(v, bool):
            raise ValueError(f"config limits.{k} must be a positive number, got {v!r}")
        try:
            n = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"config limits.{k} must be a positive number, got {v!r}") from None
        if n < 0 or (n == 0 and k != "max_memory_mb"):  # 0 = automatic
            raise ValueError(f"config limits.{k} must be > 0, got {v!r}")
        cfg["limits"][k] = int(n) if n == int(n) else n
    for k in ("allowed_executables", "git_readonly_subcommands", "extra_deny_patterns"):
        v = cfg.get("runner", {}).get(k)
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise ValueError(f"config runner.{k} must be a list of strings")
    if not isinstance(cfg.get("workspace", {}).get("ignore"), list):
        raise ValueError("config workspace.ignore must be a list")
    if not isinstance(cfg.get("plugins") or [], list):
        raise ValueError("config plugins must be a list of file paths")
    cfg["plugins"] = cfg.get("plugins") or []
    cmd = cfg.get("regression", {}).get("command")
    if cmd is not None and not (isinstance(cmd, str) or (isinstance(cmd, list) and cmd)):
        raise ValueError("config regression.command must be null, a string or a non-empty list")
    jx = cfg.get("regression", {}).get("junit_xml")
    if jx is not None and not (isinstance(jx, str) and jx.strip()) and not (
            isinstance(jx, list) and jx and all(isinstance(x, str) and x.strip() for x in jx)):
        raise ValueError("config regression.junit_xml must be null, a path/glob or a list of them")
    ts = cfg.get("regression", {}).get("timeout_s")
    if ts is not None and (isinstance(ts, bool) or not isinstance(ts, (int, float)) or ts <= 0):
        raise ValueError("config regression.timeout_s must be a positive number of seconds")
    if cfg.get("regression", {}).get("select", "all") not in ("all", "affected"):
        raise ValueError("config regression.select must be 'all' or 'affected'")
    env = cfg.get("regression", {}).get("env") or {}
    if not isinstance(env, dict) or not all(isinstance(k, str) and isinstance(v, (str, int, float)) for k, v in env.items()):
        raise ValueError("config regression.env must map variable names to strings")
    bad = sorted(k for k in env if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) or k.upper() in PROTECTED_ENV
                 or k.upper().startswith(("LD_", "DYLD_")))
    if bad:
        raise ValueError(f"config regression.env may not set {bad} (they change which code runs)")
    cfg["regression"]["env"] = {k: str(v) for k, v in env.items()}
    a = cfg.get("audit", {})
    if isinstance(a.get("mutation_probe"), bool):  # YAML 1.1 reads `off`/`on` as booleans
        a["mutation_probe"] = "auto" if a["mutation_probe"] else "off"
    if a.get("mutation_probe") not in ("auto", "off"):
        raise ValueError("config audit.mutation_probe must be 'auto' or 'off'")
    lo, hi = float(a.get("mutation_min_kill_ratio", 0.5)), float(a.get("mutation_warn_kill_ratio", 0.8))
    if not (0 <= lo <= hi <= 1):
        raise ValueError("config audit: need 0 <= mutation_min_kill_ratio <= mutation_warn_kill_ratio <= 1")
    return cfg


def load_config(root: Path, explicit: Path | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    if explicit and not Path(explicit).is_file():
        raise FileNotFoundError(f"config file not found: {explicit}")
    candidates = [explicit] if explicit else [Path(root) / n for n in CONFIG_NAMES]
    for c in candidates:
        if c and Path(c).is_file():
            cfg = _merge(cfg, load_file(Path(c)))
            cfg["_source"] = str(c)
            break
    return validate_config(cfg)
