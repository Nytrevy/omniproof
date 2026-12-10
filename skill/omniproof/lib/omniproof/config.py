"""Configuration: defaults in code, optional override file (YAML if PyYAML is present, else JSON)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

DEFAULTS: dict = {
    "limits": {
        "max_verify_runs": 8,          # budget of `omniproof run` per contract (anti infinite fix loops)
        "max_step_attempts": 3,        # per plan step before escalating to the user
        "command_timeout_s": 300,
        "max_output_bytes": 200_000,
        "max_file_bytes_hashed": 20_000_000,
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
                   ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "build", ".tox", ".idea", ".vscode"],
    },
    "regression": {
        "command": None,               # e.g. ["python", "-m", "pytest", "-q"]
        "strict_api": False,           # removed public Python symbols block VERIFIED when True
    },
    "audit": {
        "mutation_probe": "auto",      # auto | off
        "mutation_max_mutants": 6,
        "mutation_min_kill_ratio": 0.5,      # below: blocking (on CHANGED lines only, see docs/BENCHMARK.md)
        "mutation_warn_kill_ratio": 0.8,     # below: warning (equivalent mutants make 100% unreachable)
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
    text = Path(path).read_text(encoding="utf-8")
    if path.suffix in (".yaml", ".yml"):
        try:
            import yaml  # optional dependency
        except ImportError as exc:  # pragma: no cover - depends on environment
            raise RuntimeError(f"{path} is YAML but PyYAML is not installed; use a .json config instead") from exc
        data = yaml.safe_load(text) or {}
    else:
        data = json.loads(text or "{}")
    if not isinstance(data, dict):
        raise ValueError(f"config {path} must be a mapping")
    return data


def load_config(root: Path, explicit: Path | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    candidates = [explicit] if explicit else [Path(root) / n for n in CONFIG_NAMES]
    for c in candidates:
        if c and Path(c).is_file():
            cfg = _merge(cfg, load_file(Path(c)))
            cfg["_source"] = str(c)
            break
    return cfg
