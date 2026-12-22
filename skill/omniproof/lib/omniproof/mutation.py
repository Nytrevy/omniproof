"""Mutation probe: do the tests actually detect injected faults?

Works on an isolated temporary copy of the workspace; the real files are never modified.
"""
from __future__ import annotations

import ast
import difflib
import os
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import clike, jsmut
from .util import write_text as _wt

CMP_SWAP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq,
            ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
BIN_SWAP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult,
            ast.FloorDiv: ast.Mult, ast.Mod: ast.FloorDiv}
BOOL_SWAP = {ast.And: ast.Or, ast.Or: ast.And}
# argument-less normalisation calls whose removal changes behaviour only for some inputs (`s.lower()` -> `s`)
NORMALIZERS = {"lower", "upper", "strip", "lstrip", "rstrip", "casefold", "title", "capitalize"}
# calls whose string arguments are messages, not logic: mutating them only creates equivalent mutants
_MESSAGE_CALLS = {"print", "debug", "info", "warning", "warn", "error", "exception", "critical", "log", "write", "echo"}
_FORMAT_RE = re.compile(r"\{[^{}]*\}|%[-+ #0]*\d*(?:\.\d+)?[sdifrxXeEgGc%]")


class _Mutator(ast.NodeTransformer):
    """target=None -> only collect sites; target=i -> apply the i-th mutation."""

    def __init__(self, target: int | None = None):
        self.target = target
        self.sites: list[tuple[str, int, str]] = []  # (kind, line, description)
        self.applied = None
        self.func_depth = 0
        self.no_str = 0  # > 0 inside messages, docstrings, f-strings, dict keys and subscripts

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

    def _quiet(self, node, fields=None):
        """Visit `node` (or only `fields` of it) without creating string-constant mutants."""
        self.no_str += 1
        try:
            if fields is None:
                return self.generic_visit(node)
            for f in fields:
                v = getattr(node, f, None)
                if isinstance(v, list):
                    setattr(node, f, [self.visit(x) if isinstance(x, ast.AST) else x for x in v])
                elif isinstance(v, ast.AST):
                    setattr(node, f, self.visit(v))
            return node
        finally:
            self.no_str -= 1

    def visit_Expr(self, node):
        # docstrings and bare string statements are documentation
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            return node
        self.generic_visit(node)
        return node

    def visit_Raise(self, node):
        return self._quiet(node)  # exception messages: tests rarely pin them, mutants would be equivalent

    def visit_Assert(self, node):
        node.test = self.visit(node.test)
        if node.msg is not None:
            self._quiet(node, ["msg"])
        return node

    def visit_JoinedStr(self, node):
        return self._quiet(node)

    def visit_Dict(self, node):
        node.keys = [self._quiet(k) if isinstance(k, ast.Constant) else (self.visit(k) if k is not None else None)
                     for k in node.keys]
        node.values = [self.visit(v) for v in node.values]
        return node

    def visit_Subscript(self, node):
        v = node.value
        if (isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute) and v.func.attr == "split" and len(v.args) == 2
                and _int_value(v.args[1]) is not None and _int_value(node.slice) == 0):
            v.func = self.visit(v.func)  # s.split(x, 1)[0]: a larger maxsplit gives the same first part
            v.args[0] = self.visit(v.args[0])
        else:
            node.value = self.visit(node.value)
        if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
            return node  # d["key"]: a lookup key, not logic
        node.slice = self.visit(node.slice)
        return node

    def visit_Call(self, node):
        f = node.func
        fname = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
        if fname in _MESSAGE_CALLS:
            node.func = self.visit(node.func)
            return self._quiet(node, ["args", "keywords"])
        self.generic_visit(node)
        if (self.func_depth and isinstance(node.func, ast.Attribute) and node.func.attr in NORMALIZERS
                and not node.args and not node.keywords):
            if self._site("call", node, f"remove .{node.func.attr}()"):
                return node.func.value
        return node

    def visit_Slice(self, node):
        # integer bounds get the dedicated slice mutation below, not the generic constant one (no duplicates)
        for field in ("lower", "upper", "step"):
            v = getattr(node, field)
            if v is not None and (field == "step" or _int_value(v) is None):
                setattr(node, field, self.visit(v))
        if not self.func_depth:
            return node
        for field, delta in (("lower", 1), ("upper", -1)):
            v = _int_value(getattr(node, field))
            if v is not None and self._site("slice", node, f"slice {field} {v} -> {v + delta}"):
                setattr(node, field, ast.copy_location(_int_node(v + delta), getattr(node, field)))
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
        elif isinstance(v, str) and v and not self.no_str and not _FORMAT_RE.search(v):
            if self._site("str", node, f"{_short(v)} -> ''"):
                return ast.copy_location(ast.Constant(value=""), node)
        return node


def _int_value(node):
    """Integer value of a constant slice bound (`2`, `-1`), else None."""
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant)
            and type(node.operand.value) is int):
        return -node.operand.value
    return None


def _int_node(v: int):
    return ast.Constant(value=v) if v >= 0 else ast.UnaryOp(op=ast.USub(), operand=ast.Constant(value=-v))


def _short(v: str) -> str:
    return repr(v if len(v) <= 20 else v[:17] + "...")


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


LOW_PRIORITY = ("const", "str", "kept")  # constants are used only when logic mutations do not fill the budget


def _new_constants_first(all_sites: list, old: str, new: str) -> list:
    """A constant that the edit only carried over (`f(x, 2)` -> `g(f(x, 2))`) is not the work's logic: such sites are
    marked "kept" and used only when the changed lines offer nothing else."""
    a, b = old.splitlines(), new.splitlines()
    before: dict[int, str] = {}
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "replace":
            before.update(dict.fromkeys(range(j1 + 1, j2 + 1), "\n".join(a[i1:i2])))
    out = []
    for s in all_sites:
        value = s[2].split(" -> ")[0] if s[0] == "const" else None
        kept = value and re.search(rf"(?<![\w.]){re.escape(value)}(?![\w.])", before.get(s[1], ""))
        out.append(("kept",) + tuple(s[1:]) if kept else s)
    return out


def choose(all_sites: list, limit: int, lines: set[int] | None = None) -> list[int]:
    """Prefer operator/return/call/slice mutations, spread evenly; restricted to `lines` when given; deterministic.

    The result never exceeds `limit` (audit.mutation_max_mutants), whatever operators exist."""
    if limit <= 0:
        return []
    idx = [i for i, s in enumerate(all_sites) if lines is None or s[1] in lines]
    ranked = [i for i in idx if all_sites[i][0] not in LOW_PRIORITY]
    if len(ranked) < limit:
        ranked += [i for i in idx if all_sites[i][0] == "const"]
    if len(ranked) < limit:
        ranked += [i for i in idx if all_sites[i][0] == "str"]
    if not ranked:
        ranked = [i for i in idx if all_sites[i][0] == "kept"]
    if len(ranked) <= limit:
        return ranked
    step = len(ranked) / limit
    return sorted({ranked[int(k * step)] for k in range(limit)})


def import_path(root: Path, space: Path) -> str:
    """PYTHONPATH for a copy of the project: its `src/` and root first, then the user's own entries moved into the copy.
    Without it a package that is also installed was imported from site-packages and every fault "survived"."""
    out = [str(space / "src")] if (space / "src").is_dir() else []
    out.append(str(space))
    for e in filter(None, os.environ.get("PYTHONPATH", "").split(os.pathsep)):
        try:
            e = str(space / Path(e).resolve().relative_to(root))
        except (ValueError, OSError):
            pass
        if e not in out:
            out.append(e)
    return os.pathsep.join(out)


def _loaded_from(source_rel: str, ws: Path, runner, env: dict) -> str | None:
    """Where Python finds the module when that is outside the copy; None when it is the copy's, or unknown."""
    parts = list(Path(source_rel).with_suffix("").parts)
    parts = parts[1:] if parts and parts[0] == "src" else parts
    parts = parts[:-1] if parts and parts[-1] == "__init__" else parts
    if not parts or not all(p.isidentifier() for p in parts):
        return None
    code = "import importlib.util as u,sys; s=u.find_spec(sys.argv[1]); print(s.origin if s and s.origin else '')"
    r = runner.run(["python", "-c", code, ".".join(parts)], cwd=ws, timeout=30, env_extra=env)
    lines = [x.strip() for x in str(r.stdout or "").splitlines() if x.strip()] if r.exit_code == 0 else []
    if not lines:
        return None
    try:
        Path(lines[-1]).resolve().relative_to(ws.resolve())
        return None
    except (ValueError, OSError):
        return lines[-1]


def probe(root: Path, source_rel: str, test_cmd, runner, ignore: list[str], max_mutants: int = 6,
          timeout: float | None = None, baseline_source: str | None = None, extra_check=None,
          fallback_cmd=None, workers: int = 1) -> dict:
    """Mutate `source_rel` (only lines changed since `baseline_source`, when given) and re-run the tests.

    `test_cmd` may be None when `extra_check` is given. `extra_check(workspace_copy) -> bool` returns True when it
    detects a fault (the contract's acceptance examples): a mutant is killed by the tests OR by it.
    `workers` mutants run at the same time, each in its own copy of the project.
    `fallback_cmd` replaces `test_cmd` when that one does not pass on the unmodified copy."""
    if not test_cmd and extra_check is None:
        raise ValueError("nothing to run against the mutants")
    root = Path(root).resolve()
    src_path = (root / source_rel).resolve()
    src_path.relative_to(root)  # raises if outside
    js = jsmut.is_js(source_rel)
    if js:
        _sites, _mutate = jsmut.sites, jsmut.mutate
    elif clike.lang(source_rel):
        _sites, _mutate = clike.sites_for(source_rel), clike.mutate_for(source_rel)
    else:
        _sites, _mutate = sites, mutate
    try:
        source = src_path.read_text(encoding="utf-8")
        all_sites = _sites(source)
    except (UnicodeDecodeError, SyntaxError, ValueError) as e:
        return {"status": "unverifiable", "reason": f"cannot parse {source_rel}: {e}", "file": source_rel}
    lines = changed_lines(baseline_source, source)
    if lines is not None:
        all_sites = _new_constants_first(all_sites, baseline_source, source)
    chosen = choose(all_sites, max_mutants, lines)
    if not chosen:
        where = "changed lines of " if lines is not None else ""
        return {"status": "unverifiable", "reason": f"no mutable logic in {where}source", "file": source_rel}
    workers = max(1, min(int(workers), len(chosen), (os.cpu_count() or 2) // 2 or 1))
    tmp = Path(tempfile.mkdtemp(prefix="omniproof-mut-"))
    try:
        ws = tmp / "ws"
        shutil.copytree(root, ws, ignore=shutil.ignore_patterns(*ignore), symlinks=True)  # never follow links out of the project
        runner.allow_root(tmp)
        env = {"PYTHONPATH": import_path(root, ws)}
        nm = root / "node_modules"
        if js and nm.is_dir() and not (ws / "node_modules").exists():
            try:  # dependencies are read, never mutated: link instead of copying them
                os.symlink(nm, ws / "node_modules", target_is_directory=True)
            except OSError:
                pass
        def full(c):
            return list(c) + (["-x", "-q", "-p", "no:cacheprovider"] if any("pytest" in str(a) for a in c) else [])

        cmd = full(test_cmd or [])
        per_timeout = 30.0
        if cmd:
            base = runner.run(cmd, cwd=ws, timeout=timeout, env_extra=env)
            if base.exit_code != 0 and fallback_cmd:
                cmd = full(fallback_cmd)
                base = runner.run(cmd, cwd=ws, timeout=timeout, env_extra=env)
            if base.exit_code != 0:
                return {"status": "error", "reason": "tests do not pass on the unmodified copy",
                        "file": source_rel, "exit_code": base.exit_code}
            per_timeout = max(10.0, base.duration_s * (3 if workers == 1 else 6) + 5)
        if extra_check is not None and extra_check(ws):
            return {"status": "error", "reason": "acceptance examples do not pass on the unmodified copy", "file": source_rel}

        def try_one(idx, space):
            mutated, applied = _mutate(source, idx)
            _wt(space / source_rel, mutated)
            killed = False
            if cmd:
                r = runner.run(cmd, cwd=space, timeout=per_timeout, env_extra={**env, "PYTHONPATH": import_path(root, space)})
                killed = r.timed_out or r.exit_code != 0
            if not killed and extra_check is not None:
                killed = bool(extra_check(space))
            return {"mutation": applied[0] if applied else "?", "line": applied[1] if applied else 0, "killed": killed}

        # one worker, one private copy of the project (made before any mutant is written): mutants never see each other
        spaces = [ws] + [tmp / f"ws{k}" for k in range(1, workers)]
        for space in spaces[1:]:
            shutil.copytree(ws, space, symlinks=True)

        def work(k):
            return [(i, try_one(chosen[i], spaces[k])) for i in range(k, len(chosen), workers)]

        if workers == 1:
            done = work(0)
        else:
            with ThreadPoolExecutor(workers) as pool:
                done = [x for part in pool.map(work, range(workers)) for x in part]
        results = [r for _i, r in sorted(done, key=lambda x: x[0])]
        killed = sum(1 for r in results if r["killed"])
        if not killed and cmd and source_rel.endswith(".py"):
            where = _loaded_from(source_rel, ws, runner, env)
            if where:  # an installed copy of the package wins over the project's: no fault was ever executed
                return {"status": "unverifiable", "file": source_rel, "reason": f"the tests import another copy of it ({where}), "
                        "so injected faults never ran; install the project in editable mode or set PYTHONPATH"}
        return {"status": "ok", "file": source_rel, "sites": len(all_sites), "scope": "changed lines" if lines is not None else "whole file",
                "total": len(results),
                "killed": killed, "ratio": round(killed / len(results), 3) if results else 0.0,
                "survivors": [r for r in results if not r["killed"]], "mutants": results}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
