"""Mutation probe: do the tests actually detect injected faults?

Works on an isolated temporary copy of the workspace; the real files are never modified.
"""
from __future__ import annotations

import ast
import difflib
import shutil
import tempfile
from pathlib import Path
from .util import write_text as _wt

CMP_SWAP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq,
            ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
BIN_SWAP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult,
            ast.FloorDiv: ast.Mult, ast.Mod: ast.FloorDiv}
BOOL_SWAP = {ast.And: ast.Or, ast.Or: ast.And}


class _Mutator(ast.NodeTransformer):
    """target=None -> only collect sites; target=i -> apply the i-th mutation."""

    def __init__(self, target: int | None = None):
        self.target = target
        self.sites: list[tuple[str, int, str]] = []  # (kind, line, description)
        self.applied = None
        self.func_depth = 0

    def visit_If(self, node):
        # `if __name__ == "__main__":` is entry-point glue that importing tests never execute: not mutated
        t = node.test
        if (isinstance(t, ast.Compare) and isinstance(t.left, ast.Name) and t.left.id == "__name__"
                and len(t.comparators) == 1 and isinstance(t.comparators[0], ast.Constant) and t.comparators[0].value == "__main__"):
            return node
        self.generic_visit(node)
        return node

    def _site(self, kind, node, desc) -> bool:
        idx = len(self.sites)
        self.sites.append((kind, getattr(node, "lineno", 0), desc))
        if idx == self.target:
            self.applied = (desc, getattr(node, "lineno", 0))
            return True
        return False

    def visit_FunctionDef(self, node):
        self.func_depth += 1
        self.generic_visit(node)
        self.func_depth -= 1
        return node

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Compare(self, node):
        self.generic_visit(node)
        for i, op in enumerate(node.ops):
            swap = CMP_SWAP.get(type(op))
            if swap and self._site("op", node, f"{type(op).__name__} -> {swap.__name__}"):
                node.ops[i] = swap()
        return node

    def visit_BinOp(self, node):
        self.generic_visit(node)
        swap = BIN_SWAP.get(type(node.op))
        if swap and self._site("op", node, f"{type(node.op).__name__} -> {swap.__name__}"):
            node.op = swap()
        return node

    def visit_AugAssign(self, node):
        self.generic_visit(node)
        swap = BIN_SWAP.get(type(node.op))
        if swap and self._site("op", node, f"{type(node.op).__name__}= -> {swap.__name__}="):
            node.op = swap()
        return node

    def visit_BoolOp(self, node):
        self.generic_visit(node)
        swap = BOOL_SWAP.get(type(node.op))
        if swap and self._site("op", node, f"{type(node.op).__name__} -> {swap.__name__}"):
            node.op = swap()
        return node

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Not) and self._site("op", node, "remove 'not'"):
            return node.operand
        return node

    def visit_Return(self, node):
        self.generic_visit(node)
        if node.value is not None and not (isinstance(node.value, ast.Constant) and node.value.value is None):
            if self._site("return", node, "return None"):
                return ast.copy_location(ast.Return(value=ast.Constant(value=None)), node)
        return node

    def visit_Constant(self, node):
        if self.func_depth == 0:  # module/class-level constants are configuration, not tested logic
            return node
        v = node.value
        if isinstance(v, bool):
            if self._site("const", node, f"{v} -> {not v}"):
                return ast.copy_location(ast.Constant(value=not v), node)
        elif isinstance(v, int):
            if self._site("const", node, f"{v} -> {v + 1}"):
                return ast.copy_location(ast.Constant(value=v + 1), node)
        return node


def sites(source: str) -> list[tuple[str, int, str]]:
    m = _Mutator(None)
    m.visit(ast.parse(source))
    return m.sites


def mutate(source: str, index: int) -> tuple[str, tuple]:
    tree = ast.parse(source)
    m = _Mutator(index)
    tree = m.visit(tree)
    ast.fix_missing_locations(tree)
    return ast.unparse(tree), m.applied


def changed_lines(old: str | None, new: str) -> set[int] | None:
    """1-based line numbers of `new` that differ from `old` (None = whole file is new)."""
    if old is None:
        return None
    sm = difflib.SequenceMatcher(None, old.splitlines(), new.splitlines(), autojunk=False)
    out = set()
    for tag, _i1, _i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "insert"):
            out.update(range(j1 + 1, j2 + 1))
    return out


def choose(all_sites: list, limit: int, lines: set[int] | None = None) -> list[int]:
    """Prefer operator/return mutations, spread evenly; restricted to `lines` when given; deterministic."""
    idx = [i for i, s in enumerate(all_sites) if lines is None or s[1] in lines]
    ranked = [i for i in idx if all_sites[i][0] != "const"]
    if len(ranked) < limit:
        ranked += [i for i in idx if all_sites[i][0] == "const"]
    if len(ranked) <= limit:
        return ranked
    step = len(ranked) / limit
    return sorted({ranked[int(k * step)] for k in range(limit)})


def probe(root: Path, source_rel: str, test_cmd, runner, ignore: list[str], max_mutants: int = 6,
          timeout: float | None = None, baseline_source: str | None = None) -> dict:
    """Mutate `source_rel` (only lines changed since `baseline_source`, when given) and re-run the tests."""
    root = Path(root).resolve()
    src_path = (root / source_rel).resolve()
    src_path.relative_to(root)  # raises if outside
    try:
        source = src_path.read_text(encoding="utf-8")
        all_sites = sites(source)
    except (UnicodeDecodeError, SyntaxError, ValueError) as e:
        return {"status": "unverifiable", "reason": f"cannot parse {source_rel}: {e}", "file": source_rel}
    lines = changed_lines(baseline_source, source)
    chosen = choose(all_sites, max_mutants, lines)
    if not chosen:
        where = "changed lines of " if lines is not None else ""
        return {"status": "unverifiable", "reason": f"no mutable logic in {where}source", "file": source_rel}
    tmp = Path(tempfile.mkdtemp(prefix="omniproof-mut-"))
    try:
        ws = tmp / "ws"
        shutil.copytree(root, ws, ignore=shutil.ignore_patterns(*ignore), symlinks=True)  # never follow links out of the project
        runner.allow_root(tmp)
        env = {"PYTHONPATH": str(ws)}
        cmd = list(test_cmd)
        if any("pytest" in str(a) for a in cmd):
            cmd += ["-x", "-q", "-p", "no:cacheprovider"]
        base = runner.run(cmd, cwd=ws, timeout=timeout, env_extra=env)
        if base.exit_code != 0:
            return {"status": "error", "reason": "tests do not pass on the unmodified copy",
                    "file": source_rel, "exit_code": base.exit_code}
        per_timeout = max(10.0, base.duration_s * 3 + 5)
        target = ws / source_rel
        results = []
        for idx in chosen:
            mutated, applied = mutate(source, idx)
            _wt(target, mutated)
            r = runner.run(cmd, cwd=ws, timeout=per_timeout, env_extra=env)
            killed = r.timed_out or r.exit_code != 0
            results.append({"mutation": applied[0] if applied else "?", "line": applied[1] if applied else 0,
                            "killed": killed})
        _wt(target, source)
        killed = sum(1 for r in results if r["killed"])
        return {"status": "ok", "file": source_rel, "sites": len(all_sites), "scope": "changed lines" if lines is not None else "whole file",
                "total": len(results),
                "killed": killed, "ratio": round(killed / len(results), 3) if results else 0.0,
                "survivors": [r for r in results if not r["killed"]], "mutants": results}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
