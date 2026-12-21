"""Which test files can a change reach? Static import graph of the project's Python files.

Used only with `regression.select: affected` (opt-in): `run` then re-runs the test files that import a changed module,
directly or through other modules, instead of the whole suite. It answers None ("run everything") whenever the graph
cannot be trusted: a changed file that is not Python, a changed conftest.py or package __init__.py, a deleted module,
a file that does not parse, or a test that loads code dynamically.
"""
from __future__ import annotations

import ast
from pathlib import Path

from .util import read_text

DYNAMIC = {"import_module", "__import__", "run_path", "run_module", "spec_from_file_location", "subprocess", "Popen",
           "exec", "pytester", "testdir"}


def is_test(rel: str) -> bool:
    n = rel.rsplit("/", 1)[-1]
    return n.endswith(".py") and (n.startswith("test_") or n.endswith("_test.py"))


def _names(rel: str) -> set[str]:
    """Every dotted name the file may be imported by: pkg/sub/mod.py -> pkg.sub.mod, sub.mod, mod."""
    parts = rel[:-3].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return {".".join(parts[i:]) for i in range(len(parts))}


def _imports(tree: ast.AST, rel: str) -> set[str]:
    out = set()
    pkg = rel.split("/")[:-1]
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            base = n.module or ""
            if n.level:
                up = pkg[: len(pkg) - (n.level - 1)]
                base = ".".join(up + ([base] if base else []))
            out.add(base)
            out |= {f"{base}.{a.name}" if base else a.name for a in n.names}
    return out


def _dynamic(tree: ast.AST) -> bool:
    return any((isinstance(n, ast.Name) and n.id in DYNAMIC) or (isinstance(n, ast.Attribute) and n.attr in DYNAMIC)
               or (isinstance(n, ast.arg) and n.arg in DYNAMIC)
               or (isinstance(n, ast.Import) and any(a.name.split(".")[0] in DYNAMIC for a in n.names))
               for n in ast.walk(tree))


def affected_tests(root: Path, files, changed: list[str], deleted: list[str]) -> list[str] | None:
    """Test files to run for `changed`; None = the whole suite."""
    if deleted or any(not c.endswith(".py") or c.rsplit("/", 1)[-1] in ("conftest.py", "__init__.py", "setup.py")
                      for c in changed):
        return None
    py = [f for f in files if f.endswith(".py")]
    by_name: dict[str, set[str]] = {}
    for f in py:
        for name in _names(f):
            by_name.setdefault(name, set()).add(f)
    users: dict[str, set[str]] = {f: set() for f in py}  # file -> files that import it
    always = set()
    for f in py:
        try:
            tree = ast.parse(read_text(Path(root) / f))
        except (SyntaxError, ValueError, OSError):
            return None
        if _dynamic(tree):
            if is_test(f):
                always.add(f)
            elif f not in changed:
                return None  # project code that imports by name at run time: the graph is incomplete
        for name in _imports(tree, f):
            while name:  # importing a.b.c also runs a and a.b
                for target in by_name.get(name, ()):
                    if target != f:
                        users[target].add(f)
                name = name.rpartition(".")[0]
    reach, todo = set(changed), list(changed)
    while todo:
        for u in users.get(todo.pop(), ()):
            if u not in reach:
                reach.add(u)
                todo.append(u)
    if any(f.rsplit("/", 1)[-1] == "conftest.py" for f in reach):
        return None  # fixtures reach every test below them
    return sorted(f for f in reach | always if is_test(f))
