"""Bind tests to requirements by name, so the agent does not have to write checks by hand.

Writing contract JSON was the largest part of what the skill cost an agent in live runs, and the most common source
of broken checks. The agent writes the tests it would write anyway, naming each one after the requirement it proves:

    def test_r3_unknown_sku_goes_to_pending(): ...      -> requirement R3
    def test_r4_r5_partial_fill(): ...                  -> requirements R4 and R5
    class TestR7: def test_never_negative(self): ...    -> requirement R7
    def test_r3b_unclosed_quotes(): ...                 -> requirement R3, its named case b (see cases.py)

`bind()` adds one `code.pytest` check per requirement listing exactly those tests. It runs before the freeze (by
`omniproof start`), only fills requirements that have no check yet, and never removes or changes a check. The tests
still have to fail before the work (red first) and survive mutation testing: a test named after a requirement is
not trusted more than any other test.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from .util import read_text

TAG = re.compile(r"(?:^|_)r(\d{1,3})([a-h]{0,8})(?=_|$)", re.I)
MAX_TEST_BYTES = 1_000_000


def _is_py_test(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


def _tags(name: str) -> set[str]:
    base = name[4:] if name.lower().startswith("test") else name
    return {f"R{int(n)}" for n, _cases in TAG.findall("_" + base.strip("_"))}


def letters(tagged: dict[str, list[str]]) -> dict[str, dict[str, set]]:
    """{"R3": {"b": {"tests/test_x.py"}}}: the named cases (see cases.py) that tests like test_r3b_... say they cover."""
    out: dict[str, dict[str, set]] = {}
    for tests in tagged.values():
        for t in tests:
            rel, *names = t.split("::")
            for n in names:
                base = n[4:] if n.lower().startswith("test") else n
                for num, found in TAG.findall("_" + base.strip("_")):
                    for c in found.lower():
                        out.setdefault(f"R{int(num)}", {}).setdefault(c, set()).add(rel)
    return out


def copies(root: Path, files) -> list[str]:
    """Test files inside a hidden folder or a copy of the project (backup/tests/test_x.py next to tests/test_x.py).

    An agent kept the original code in `.orig_check/`: its tests failed there, which passed for "red before the work"
    although the work was already done, and could not run any more once the copy was deleted."""
    known, out = set(files), []
    for rel in sorted(known):
        if not _is_py_test(rel):
            continue
        parts = rel.split("/")
        twin = next((t for t in ("/".join(parts[i:]) for i in range(1, len(parts))) if t in known), None)
        try:
            if any(d.startswith(".") for d in parts[:-1]) or (
                    twin and (Path(root) / rel).read_bytes() == (Path(root) / twin).read_bytes()):
                out.append(rel)
        except OSError:
            continue
    return out


def _unittest_classes(tree: ast.Module) -> set[str]:
    """Classes pytest collects whatever their name is: `class SliceTests(TestCase)`, directly or through another class here."""
    out: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = {b.attr if isinstance(b, ast.Attribute) else b.id for b in node.bases if isinstance(b, (ast.Name, ast.Attribute))}
            if bases & out or any(b.endswith("TestCase") for b in bases):
                out.add(node.name)
    return out


def find(root: Path, files) -> dict[str, list[str]]:
    """{"R3": ["tests/test_x.py::test_r3_a", ...]} for every test function or class tagged with a requirement."""
    out: dict[str, list[str]] = {}
    skip = set(copies(root, files))
    for rel in sorted(files):
        if not _is_py_test(rel) or rel in skip:
            continue
        p = Path(root) / rel
        try:
            if p.stat().st_size > MAX_TEST_BYTES:
                continue
            tree = ast.parse(read_text(p))
        except (OSError, SyntaxError, ValueError):
            continue
        unit = _unittest_classes(tree)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                for rid in _tags(node.name):
                    out.setdefault(rid, []).append(f"{rel}::{node.name}")
            elif isinstance(node, ast.ClassDef) and (node.name.startswith("Test") or node.name in unit):
                ctags = _tags(node.name[4:] if node.name.startswith("Test") else node.name)
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and sub.name.startswith("test"):
                        for rid in ctags | _tags(sub.name):
                            out.setdefault(rid, []).append(f"{rel}::{node.name}::{sub.name}")
    return {k: sorted(set(v)) for k, v in out.items()}


def bind(contract: dict, tagged: dict[str, list[str]]) -> list[str]:
    """Add a code.pytest check to each requirement that has no check and has tagged tests. Returns the bound ids."""
    bound = []
    for req in contract.get("requirements", []):
        if not isinstance(req, dict):
            continue
        # a check bound by an earlier, refused `start` is bound again: tests written since then must count
        old = [c for c in req.get("checks") or [] if isinstance(c, dict) and c.get("bound_by")]
        checks = [c for c in req.get("checks") or [] if c not in old]
        # only requirements without checks, or with nothing but checks `init` drafted, get the agent's tests
        if checks and not all(isinstance(c, dict) and c.get("drafted_by") == "init" for c in checks):
            continue
        tests = tagged.get(str(req.get("id", "")).upper())
        if tests:
            req["checks"] = checks + [{"verifier": "code", "type": "pytest", "args": {"args": tests}, "bound_by": "test name"}]
            bound.append(req["id"])
        elif old:  # its tests were renamed or deleted: better no check (blocked at `start`) than one that cannot run
            req["checks"] = checks
            bound.append(req["id"])
    return bound


def unknown_tags(contract: dict, tagged: dict[str, list[str]]) -> list[str]:
    ids = {str(r.get("id", "")).upper() for r in contract.get("requirements", []) if isinstance(r, dict)}
    return sorted((t for t in tagged if t not in ids), key=lambda s: int(s[1:]))
