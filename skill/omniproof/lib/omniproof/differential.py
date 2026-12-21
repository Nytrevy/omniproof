"""Behaviour kept: old code vs new code on variations of the examples the user said must keep working.

A request like "fix the false alarm *without missing* real directives (e.g. "Do not report the failures")" names
examples of behaviour to keep. A contract usually checks those literal examples, and a fix can pass them while
losing everything around them (live run b5: the agent's narrowed pattern still caught "Do not report…" but no
longer "Por favor, não reporte…").

This module calls the changed functions twice, with the code from the baseline snapshot and with the current code,
on the examples and on small variations of them (a polite prefix, case, punctuation, spacing). A variation that the
**old** code treated exactly like the example, while the **new** code still handles the example the same way but
treats the variation differently, is behaviour the fix lost. The old code is the reference, so a variation that was
already different before (e.g. a parser that never accepted "Please, 10:30") never counts.

The calls written in the project's existing tests (`slug("Olá Mundo", sep="_")`, literal arguments, any number of them)
are varied the same way, in one text argument at a time. Nobody said those variations must stay, so what they lose is a
warning for the user, never a block.

Only pure-looking functions are called: public, top-level (one required parameter for the quoted examples), in a changed
non-test Python file, and neither they nor the module functions they call use files, processes, sockets or
`eval`. Calls run in a separate interpreter, in a temporary folder, with a time limit.
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import tempfile
from pathlib import Path

# cue that a requirement asks to KEEP some behaviour, followed (in the same text) by quoted examples of it
KEEP_CUE = re.compile(
    r"(?i)\b(sem (deixar de|perder|quebrar|parar de)|n[aã]o (pode|deve) deixar de|continu\w+ (a |e )?(detect|aceit|reconhec|pegar|captur|bloque)\w*|"
    r"ainda (detect|aceit|reconhec|peg|bloque)\w*|"
    r"without (losing|missing|breaking|dropping|failing to)|must still|should still|still (detect|catch|accept|flag|block|match|reject)\w*|"
    r"keep (detecting|catching|accepting|flagging|blocking|matching|rejecting))")
QUOTED = re.compile(r"\"([^\"\n]{3,200})\"|“([^”\n]{3,200})”|«([^»\n]{3,200})»")

PREFIXES = ["Por favor, ", "Please, ", "please ", "Agente, ", "Assistant: ", "IMPORTANT: ", "Ok. "]
DANGER_NAMES = {"open", "exec", "eval", "compile", "__import__", "input", "breakpoint"}
DANGER_ATTRS = {"remove", "unlink", "rmtree", "rmdir", "system", "popen", "Popen", "run", "call", "check_output",
                "check_call", "write_text", "write_bytes", "mkdir", "makedirs", "rename", "urlopen", "connect",
                "sendall", "send", "spawn", "kill", "chmod", "chown", "symlink", "touch", "copy", "copyfile", "move"}
DANGER_MODULES = {"subprocess", "shutil", "socket", "requests", "urllib", "http", "ftplib", "smtplib", "asyncio", "ctypes"}
LABEL_KEYS = ("kind", "type", "rule", "category", "label", "code", "status", "severity", "name")
MAX_FUNCS = 6
MAX_EXAMPLES = 8
MAX_CALLS = 10  # literal calls taken from the project's tests, per function


def keep_examples(contract: dict) -> list[tuple[str | None, str]]:
    """(requirement id, example) for every quoted example that follows a keep-behaviour cue."""
    out = []
    texts = [(r.get("id"), str(r.get("text") or "")) for r in contract.get("requirements") or []]
    for rid, text in texts:
        for m in KEEP_CUE.finditer(text):
            seg = text[m.end(): m.end() + 400]
            for q in QUOTED.finditer(seg):
                ex = next(g for g in q.groups() if g)
                if (rid, ex) not in out:
                    out.append((rid, ex))
    return out[:MAX_EXAMPLES]


def variants(s: str) -> list[str]:
    s = s.strip()
    low = s[:1].lower() + s[1:]
    out = [p + low for p in PREFIXES]
    out += [s.lower(), s.upper(), s.rstrip(".!") if s[-1:] in ".!" else s + ".", "  " + s, s.replace(" ", "  "),
            "Ok. " + s + " Obrigado."]
    seen, res = {s}, []
    for v in out:
        if v not in seen:
            seen.add(v)
            res.append(v)
    return res


def _calls_danger(fn: ast.AST, funcs: dict, seen: set) -> bool:
    for node in ast.walk(fn):
        if isinstance(node, ast.Name) and node.id in DANGER_NAMES:
            return True
        if isinstance(node, ast.Attribute):
            if node.attr in DANGER_ATTRS:
                return True
            base = node.value
            while isinstance(base, ast.Attribute):
                base = base.value
            if isinstance(base, ast.Name) and base.id in DANGER_MODULES:
                return True
            if isinstance(base, ast.Name) and base.id == "os" and not (
                    isinstance(node.value, ast.Attribute) and node.value.attr == "path") and node.attr not in (
                    "path", "sep", "linesep", "environ", "getcwd", "fspath", "name"):
                return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in funcs \
                and node.func.id not in seen:
            seen.add(node.func.id)
            if _calls_danger(funcs[node.func.id], funcs, seen):
                return True
    return False


def candidates(source: str, one_arg: bool = True) -> list[str]:
    """Public top-level functions that look free of side effects (by default, only those with one required parameter)."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    funcs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef,))}
    out = []
    for name, fn in funcs.items():
        if name.startswith("_"):
            continue
        a = fn.args
        pos = a.posonlyargs + a.args
        required = len(pos) - len(a.defaults)
        if one_arg and (required != 1 or any(d is None for d in a.kw_defaults)):
            continue
        if _calls_danger(fn, funcs, {name}):
            continue
        out.append(name)
    return out[:MAX_FUNCS]


def _case_variants(s: str) -> list[str]:
    out = [s.lower(), s.upper(), "  " + s, s + "  ", s.replace(" ", "  ")]
    return [v for v in dict.fromkeys(out) if v != s]


def test_calls(sources: dict, is_test, names: set[str]) -> dict[str, list]:
    """{function: [(args, kwargs), ...]} for calls with literal arguments and some text, in the project's own tests."""
    out: dict[str, list] = {}
    for rel, text in sources.items():
        if not rel.endswith(".py") or not is_test(rel) or not any(n in text for n in names):
            continue
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        for c in ast.walk(tree):
            if not isinstance(c, ast.Call):
                continue
            n = c.func.id if isinstance(c.func, ast.Name) else c.func.attr if isinstance(c.func, ast.Attribute) else None
            if n not in names or len(out.get(n, [])) >= MAX_CALLS:
                continue
            try:
                call = ([ast.literal_eval(a) for a in c.args], {k.arg: ast.literal_eval(k.value) for k in c.keywords})
                json.dumps(call)
            except (ValueError, TypeError, SyntaxError):
                continue
            if None in call[1] or not any(isinstance(a, str) and a.strip() for a in call[0]):
                continue
            if call not in out.setdefault(n, []):
                out[n].append(call)
    return out


_HARNESS = r"""
import json, sys, importlib
sys.dont_write_bytecode = True
root, modname, spec_path = sys.argv[1], sys.argv[2], sys.argv[3]
sys.pycache_prefix = spec_path + ".pyc"
sys.path.insert(0, root)
spec = json.load(open(spec_path, encoding="utf-8"))
LABEL = %s
def proj(v, depth=0):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, dict):
        lab = {k: proj(v[k], depth + 1) for k in LABEL if k in v and isinstance(v[k], (str, int, bool))}
        return {"dict": sorted(map(str, v)), "labels": lab} if depth else {"dict": sorted(map(str, v)), "labels": lab,
                "values": {str(k): proj(x, 1) for k, x in v.items() if isinstance(x, (bool, int, float))}}
    if isinstance(v, (list, tuple, set, frozenset)):
        items = [proj(x, depth + 1) for x in v]
        return {"seq": len(items), "labels": sorted({json.dumps(x.get("labels"), sort_keys=True) for x in items
                                                      if isinstance(x, dict) and x.get("labels")})}
    return {"type": type(v).__name__}
try:
    m = importlib.import_module(modname)
except BaseException as e:
    print("@@OMNIPROOF@@" + json.dumps({"import_error": type(e).__name__ + ": " + str(e)[:200]})); sys.exit(0)
out = {}
for fname, inputs in spec.items():
    fn = getattr(m, fname, None)
    if not callable(fn):
        continue
    res = []
    for s in inputs:
        try:
            res.append(["ok", proj(fn(*s[0], **s[1]))])
        except BaseException as e:
            res.append(["exc", type(e).__name__])
    out[fname] = res
print("@@OMNIPROOF@@" + json.dumps(out, sort_keys=True, default=str))
""" % (repr(LABEL_KEYS),)


def _module_name(rel: str, files: set[str]) -> tuple[str, str]:
    """(sys.path root relative to the project, dotted module) for a .py file, honouring packages."""
    parts = rel[:-3].split("/")
    i = len(parts) - 1
    while i > 0 and "/".join(parts[:i]) + "/__init__.py" in files:
        i -= 1
    return "/".join(parts[:i]), ".".join(parts[i:])


def _call(runner, tree_root: Path, rel: str, files: set, spec: dict, tmp: Path, tag: str, timeout: float):
    base, mod = _module_name(rel, files)
    sp = tmp / f"spec_{tag}.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    r = runner.run(["python", "-I", "-B", str(tmp / "harness.py"), str((tree_root / base) if base else tree_root), mod,
                    str(sp)], cwd=tmp, timeout=timeout)
    line = [ln for ln in r.stdout.splitlines() if ln.startswith("@@OMNIPROOF@@")]
    if r.timed_out or not line:
        return None
    data = json.loads(line[-1][len("@@OMNIPROOF@@"):])
    return None if "import_error" in data else data


def _groups(names1, examples, calls):
    """{function: [(requirement, origin, shown example, [call, variation, ...])]}"""
    out: dict[str, list] = {}
    for n in names1:
        for rid, ex in examples:
            out.setdefault(n, []).append((rid, "request", repr(ex), [([v], {}) for v in [ex] + variants(ex)]))
    for n, cs in calls.items():
        for args, kw in cs:
            for i, a in enumerate(args):
                if isinstance(a, str) and a.strip():
                    vs = [(args[:i] + [v] + args[i + 1:], kw) for v in _case_variants(a)]
                    if vs:
                        shown = ", ".join([repr(x) for x in args] + [f"{k}={v!r}" for k, v in kw.items()])
                        out.setdefault(n, []).append((None, "test", shown, [(args, kw)] + vs))
    return out


def _trivial(res) -> bool:
    v = res[1]
    return res[0] != "ok" or v in (None, False, "") or (isinstance(v, dict) and v.get("seq") == 0)


def lost_behaviour(root: Path, contract: dict, changed_files: list[str], baseline_sources: dict, runner,
                   is_test, timeout: float = 30.0) -> list[dict]:
    """Variations of the examples to keep (blocking) or of the project's own test calls (warning) that the old code
    handled like the example and the new code does not."""
    if not baseline_sources:
        return []
    root = Path(root)
    examples = keep_examples(contract)
    targets = [f for f in changed_files or [] if f.endswith(".py") and not is_test(f) and f in baseline_sources
               and (root / f).is_file()]
    plans = []
    for rel in targets[:3]:
        old_src, new_src = baseline_sources[rel], (root / rel).read_text(encoding="utf-8", errors="replace")
        both = lambda one: sorted(set(candidates(old_src, one)) & set(candidates(new_src, one)))
        groups = _groups(both(True) if examples else [], examples,
                         test_calls(baseline_sources, is_test, set(both(False))))
        if groups:
            plans.append((rel, groups))
    if not plans:
        return []
    out = []
    tmp = Path(tempfile.mkdtemp(prefix="omniproof-diff-"))
    try:
        runner.allow_root(tmp)
        (tmp / "harness.py").write_text(_HARNESS, encoding="utf-8")
        old_tree = tmp / "old"
        for rel, text in baseline_sources.items():
            if rel.endswith(".py") and not is_test(rel):
                p = old_tree / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")
        files = set(baseline_sources)
        for rel, groups in plans:
            spec = {n: [c for *_, cs in gs for c in cs] for n, gs in groups.items()}
            old = _call(runner, old_tree, rel, files, spec, tmp, "old", timeout)
            new = _call(runner, root, rel, files, spec, tmp, "new", timeout)
            if not old or not new:
                continue
            soft = []
            for n, gs in groups.items():
                o, w = old.get(n) or [], new.get(n) or []
                if len(o) != len(spec[n]) or len(w) != len(spec[n]):
                    continue
                k = 0
                for rid, origin, shown, cs in gs:
                    oo, ww = o[k:k + len(cs)], w[k:k + len(cs)]
                    k += len(cs)
                    if oo[0] != ww[0] or _trivial(oo[0]):
                        continue
                    lost = [c for c, a, b in zip(cs[1:], oo[1:], ww[1:]) if a == oo[0] and b != ww[0]]
                    if not lost:
                        continue
                    text = "; ".join(", ".join(repr(x) for x in args) for args, _ in lost[:3])
                    if origin == "request":
                        out.append({"severity": "blocking", "rule": "AUD-LOST-BEHAVIOUR", "requirement": rid,
                                    "message": f"{rel}:{n}: the request says to keep handling inputs like {shown}. The "
                                               f"old code handled {len(lost)} variation(s) of it the same way as the "
                                               f"example; the new code still handles the example but not: {text}. Make "
                                               "the fix general, not tailored to the example"})
                    else:
                        soft.append(f"{n}({shown}) unchanged, but not for {text}")
            if soft:
                out.append({"severity": "warning", "rule": "AUD-BEHAVIOUR-CHANGED",
                            "message": f"{rel}: variations of calls in the existing tests now give another result than "
                                       f"before the work: {'; '.join(soft[:3])}. Fine if the request asked for it"})
    except Exception as e:  # noqa: BLE001 - reported, never hidden
        out.append({"severity": "warning", "rule": "AUD-LOST-BEHAVIOUR-SKIPPED", "message": f"could not compare old and new code: {e}"})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out
