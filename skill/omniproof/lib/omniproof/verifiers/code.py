"""Code Verification Plugin: runs tests/commands and inspects source files."""
from __future__ import annotations

import ast
import json
import re
import shutil
import tempfile
from pathlib import Path

from .. import junit, mutation
from ..security import is_trivial_command
from ..util import sha256_file, tail
from .base import ERROR, FAIL, PASS, UNVERIFIABLE, ArgError, CheckResult, Verifier, need, opt_float, opt_int


def _as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _regex(pattern, flags=0):
    try:
        return re.compile(pattern, flags)
    except (re.error, TypeError) as e:
        raise ArgError(f"invalid regex {pattern!r}: {e}") from None


_DOTTED = re.compile(r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*)*$")


_EXAMPLES_HARNESS = r"""
import json, math, sys, types
sys.dont_write_bytecode = True
mod_path, func_name, cases_path = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, str(__import__("pathlib").Path(mod_path).resolve().parent))
# compiled from the source on disk, never from __pycache__: a cached .pyc with the same size and mtime second
# would run the previous version of the file
m = types.ModuleType("_omniproof_target")
m.__file__ = mod_path
sys.modules["_omniproof_target"] = m
with open(mod_path, "rb") as fh:
    exec(compile(fh.read(), mod_path, "exec"), m.__dict__)
fn = m
for part in func_name.split("."):
    fn = getattr(fn, part)
cases = json.load(open(cases_path, encoding="utf-8"))
out = []
for c in cases:
    try:
        got = fn(*c.get("args", []), **c.get("kwargs", {}))
        out.append({"ok": True, "value": json.loads(json.dumps(got, default=repr))})
    except BaseException as e:
        out.append({"ok": False, "exc": type(e).__name__, "msg": str(e)[:200]})
print("@@OMNIPROOF@@" + json.dumps(out))
"""


def _same(got, want, tol):
    if isinstance(got, (int, float)) and isinstance(want, (int, float)) and not isinstance(got, bool) and not isinstance(want, bool):
        return abs(got - want) <= tol
    if isinstance(got, list) and isinstance(want, list):
        return len(got) == len(want) and all(_same(a, b, tol) for a, b in zip(got, want))
    if isinstance(got, dict) and isinstance(want, dict):
        return got.keys() == want.keys() and all(_same(got[k], want[k], tol) for k in got)
    return got == want


class CodeVerifier(Verifier):
    name = "code"
    categories = ("software", "automation", "skill", "security")
    description = "Executes tests/commands and inspects source code."

    def check_command(self, args, ctx):
        """Run a command (no shell) and check exit code / output. args: cmd, expect_exit=0, stdout_contains, stdout_not_contains, stdout_regex, cwd, timeout"""
        (cmd,) = need(args, "cmd")
        expect = opt_int(args, "expect_exit", 0)
        rx = _regex(args["stdout_regex"], re.M) if args.get("stdout_regex") else None
        r = ctx.runner.run(cmd, cwd=ctx.path(args.get("cwd", ".")), timeout=opt_float(args, "timeout", minimum=0.001))
        out = r.stdout + "\n" + r.stderr
        problems = []
        if r.timed_out:
            problems.append("timed out")
        elif r.exit_code != expect:
            problems.append(f"exit code {r.exit_code} (expected {expect})")
        for s in _as_list(args.get("stdout_contains")):
            if s not in out:
                problems.append(f"output lacks {s!r}")
        for s in _as_list(args.get("stdout_not_contains")):
            if s in out:
                problems.append(f"output contains forbidden {s!r}")
        if rx is not None and not rx.search(out):
            problems.append(f"output does not match /{args['stdout_regex']}/")
        data = {"argv": r.argv, "exit_code": r.exit_code, "duration_s": round(r.duration_s, 3),
                "stdout_tail": tail(r.stdout, 1500), "stderr_tail": tail(r.stderr, 800),
                "trivial_command": is_trivial_command(r.argv)}
        if problems:
            return CheckResult(FAIL, "; ".join(problems), data)
        return CheckResult(PASS, f"exit {r.exit_code} as expected", data)

    def check_pytest(self, args, ctx):
        """Run pytest with JUnit capture; fail on failures/errors, too few tests or (by default) skipped tests. args: args=[], min_tests=1, allow_skipped=false, cwd, timeout"""
        pargs = [str(a) for a in _as_list(args.get("args")) if not isinstance(a, (dict, list))]
        if any(a.startswith("--junit") for a in pargs):
            raise ArgError("--junitxml is managed by the verifier; remove it from args")
        min_tests = opt_int(args, "min_tests", 1, minimum=0)
        timeout = opt_float(args, "timeout", minimum=0.001)
        tmp = Path(tempfile.mkdtemp(prefix="omniproof-junit-"))
        try:
            xml = tmp / "junit.xml"
            ctx.runner.allow_root(tmp)
            cmd = ["python", "-m", "pytest", *pargs, "-q", "-p", "no:cacheprovider", f"--junitxml={xml}"]
            r = ctx.runner.run(cmd, cwd=ctx.path(args.get("cwd", ".")), timeout=timeout)
            data = {"argv": r.argv, "exit_code": r.exit_code, "duration_s": round(r.duration_s, 3),
                    "stdout_tail": tail(r.stdout, 1500), "test_runner": "pytest", "timed_out": r.timed_out}
            if r.timed_out:
                return CheckResult(FAIL, f"pytest timed out after {r.duration_s:.0f}s", data)
            if not xml.exists():
                if "No module named pytest" in (r.stdout + r.stderr):
                    return CheckResult(ERROR, "pytest is not installed for this Python; install it "
                                              "(python -m pip install pytest) or use code.command", data)
                data["stderr_tail"] = tail(r.stderr, 800)
                return CheckResult(ERROR, f"pytest produced no JUnit report (exit {r.exit_code})", data)
            try:
                parsed = junit.parse(xml)
            except ValueError as e:
                return CheckResult(ERROR, str(e), data)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        c = parsed["counts"]
        data.update(counts=c, cases=dict(list(parsed["cases"].items())[:300]))
        executed = c["tests"] - c["skipped"]
        problems = []
        if c["failed"] or c["error"]:
            bad = [k for k, v in parsed["cases"].items() if v in ("failed", "error")][:10]
            problems.append(f"{c['failed']} failed, {c['error']} errors: {bad}")
        if executed < min_tests:
            problems.append(f"only {executed} test(s) actually executed (min {min_tests})")
        skipped = [k for k, v in parsed["cases"].items() if v == "skipped"]
        before = ctx.baseline_cases or {}
        # a test that was already skipped before the work (no git checkout, no network...) is not the work's fault
        old = [k for k in skipped if before.get(k) == "skipped"]
        if old:
            data["skipped_before_the_work"] = old[:20]
        new_skips = len(skipped) - len(old) if skipped else c["skipped"]
        if new_skips and not args.get("allow_skipped", False):
            problems.append(f"{new_skips} test(s) skipped" + (f" ({len(old)} more were already skipped before the work)"
                                                               if old else ""))
        if r.exit_code not in (0,) and not problems:
            problems.append(f"pytest exit code {r.exit_code}")
        if problems:
            return CheckResult(FAIL, "; ".join(problems), data)
        return CheckResult(PASS, f"{executed} tests executed, all passed"
                           + (f"; {len(old)} skipped as before the work" if old else ""), data)

    def check_suite(self, args, ctx):
        """The project's whole test suite, as `run` already runs it for the regression check: every test that passed before the work still passes (no extra run). args: none"""
        bt = ctx.baseline_tests
        if not bt or not bt.get("counts"):
            note = (bt or {}).get("junit_error") or (bt or {}).get("junit_note") or (
                "timed out: raise regression.timeout_s" if (bt or {}).get("timed_out") else "")
            return CheckResult(ERROR, "the baseline has no per-test results"
                               + (f" ({note})" if note else " (no test command found: set regression.command)")
                               + "; run `start` again", {})
        if ctx.regression is None:  # before the work: the baseline itself is the proof the suite ran
            c = bt["counts"]
            return CheckResult(PASS, f"baseline recorded: {c.get('passed', 0)} passing test(s)", {"counts": c})
        cmp = ctx.regression
        if cmp.get("suite_skipped"):
            return CheckResult(ERROR, "not run yet: fix the failing checks first, the suite runs once they pass", {})
        bad = [f for f in cmp.get("findings") or [] if f.get("rule") in
               ("REG-BROKEN-TESTS", "REG-REMOVED-TESTS", "REG-SKIPPED-TESTS", "REG-COMMAND-FAILS")]
        data = {"tests_before": cmp.get("tests_before"), "tests_after": cmp.get("tests_after")}
        if not cmp.get("tests_after"):
            return CheckResult(ERROR, "the test suite gave no per-test results in this run", data)
        if bad:
            return CheckResult(FAIL, "; ".join(f["message"] for f in bad)[:600], data)
        return CheckResult(PASS, f"{(cmp.get('tests_before') or {}).get('passed', 0)} test(s) that passed before the "
                                 "work still pass", data)

    def check_examples(self, args, ctx):
        """Call a Python function with acceptance examples fixed in the contract (independent of the agent's tests). args: path, function, cases=[{args, kwargs, expect | raises}], tolerance=0, timeout"""
        path, func, cases = need(args, "path", "function", "cases")
        if not isinstance(cases, list) or not cases:
            raise ArgError("'cases' must be a non-empty list")
        if len(cases) > 500:
            raise ArgError("at most 500 examples per check")
        if not isinstance(func, str) or not _DOTTED.match(func):
            raise ArgError(f"'function' must be a dotted Python name, got {func!r}")
        for c in cases:
            if not isinstance(c, dict) or ("expect" not in c and "raises" not in c):
                raise ArgError("each case needs 'expect' or 'raises'")
        target = ctx.path(path)
        if not target.is_file():
            return CheckResult(FAIL, f"{path} does not exist")
        tol = opt_float(args, "tolerance", 0, minimum=0)
        tmp = Path(tempfile.mkdtemp(prefix="omniproof-ex-"))
        try:
            ctx.runner.allow_root(tmp)
            (tmp / "harness.py").write_text(_EXAMPLES_HARNESS, encoding="utf-8")
            (tmp / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
            r = ctx.runner.run(["python", "-I", "-B", str(tmp / "harness.py"), str(target), str(func), str(tmp / "cases.json")],
                               cwd=ctx.root, timeout=opt_float(args, "timeout", minimum=0.001))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        files = {ctx.rel(target): sha256_file(target)}
        data = {"argv": r.argv[:2] + ["<harness>", ctx.rel(target), str(func)], "exit_code": r.exit_code,
                "stderr_tail": tail(r.stderr, 800)}
        marker = [ln for ln in r.stdout.splitlines() if ln.startswith("@@OMNIPROOF@@")]
        if r.timed_out or not marker:
            return CheckResult(ERROR, f"could not call {func} from {path} (exit {r.exit_code}): {tail(r.stderr, 200)}", data, files)
        results = json.loads(marker[-1][len("@@OMNIPROOF@@"):])
        bad = []
        for i, (c, res) in enumerate(zip(cases, results)):
            parts = [repr(a) for a in c.get("args", [])] + [f"{k}={v!r}" for k, v in (c.get("kwargs") or {}).items()]
            call = f"{func}({', '.join(parts)})"
            if "raises" in c:
                if res["ok"] or res["exc"] != c["raises"]:
                    bad.append(f"{call}: expected {c['raises']}, got " + (repr(res["value"]) if res["ok"] else res["exc"]))
            elif not res["ok"]:
                bad.append(f"{call}: raised {res['exc']}: {res['msg'][:80]}")
            elif not _same(res["value"], c["expect"], tol):
                bad.append(f"{call}: expected {c['expect']!r}, got {res['value']!r}")
        data.update(examples=len(cases), failures=bad[:20])
        if bad:
            return CheckResult(FAIL, f"{len(bad)}/{len(cases)} acceptance example(s) failed: " + "; ".join(bad[:3]), data, files)
        return CheckResult(PASS, f"all {len(cases)} acceptance example(s) of {func} hold", data, files)

    def check_file_exists(self, args, ctx):
        """File exists and is not empty. args: path, min_bytes=1"""
        (path,) = need(args, "path")
        p = ctx.path(path)
        if not p.is_file():
            return CheckResult(FAIL, f"{path} does not exist")
        size = p.stat().st_size
        if size < int(args.get("min_bytes", 1)):
            return CheckResult(FAIL, f"{path} has {size} bytes", files=ctx.fingerprint([p]))
        return CheckResult(PASS, f"{path} exists ({size} bytes)", {"bytes": size, "structural": True},
                           ctx.fingerprint([p]))

    def check_file_contains(self, args, ctx):
        """File contains (or with absent=true, does not contain) text or regex. args: path, text|regex, absent=false"""
        (path,) = need(args, "path")
        p = ctx.path(path)
        if not p.is_file():
            return CheckResult(FAIL, f"{path} does not exist")
        content = ctx.read(p)
        if "regex" in args:
            found = _regex(args["regex"], re.M).search(content) is not None
            what = f"/{args['regex']}/"
        elif "text" in args:
            found = args["text"] in content
            what = repr(args["text"])
        else:
            raise ArgError("file_contains needs 'text' or 'regex'")
        absent = bool(args.get("absent", False))
        ok = (not found) if absent else found
        verb = "absent from" if absent else "present in"
        return CheckResult(PASS if ok else FAIL, f"{what} {'is' if ok else 'is NOT'} {verb} {path}",
                           {"structural": True}, ctx.fingerprint([p]))

    def check_python_syntax(self, args, ctx):
        """All given Python files parse. args: paths (globs allowed)"""
        (paths,) = need(args, "paths")
        files = ctx.expand(paths)
        if not files:
            return CheckResult(FAIL, f"no files matched {paths}")
        errors = []
        for f in files:
            try:
                ast.parse(ctx.read(f), filename=str(f))
            except SyntaxError as e:
                errors.append(f"{ctx.rel(f)}:{e.lineno}: {e.msg}")
            except ValueError as e:  # e.g. null bytes
                errors.append(f"{ctx.rel(f)}: {e}")
        fp = ctx.fingerprint(files)
        if errors:
            return CheckResult(FAIL, "; ".join(errors[:10]), {"structural": True}, fp)
        return CheckResult(PASS, f"{len(files)} file(s) parse", {"structural": True}, fp)

    def check_python_symbol(self, args, ctx):
        """A Python file defines a top-level function/class. args: path, name, kind=any|function|class"""
        path, name = need(args, "path", "name")
        p = ctx.path(path)
        if not p.is_file():
            return CheckResult(FAIL, f"{path} does not exist")
        kind = args.get("kind", "any")
        if kind not in ("any", "function", "class"):
            raise ArgError("kind must be any, function or class")
        try:
            tree = ast.parse(ctx.read(p))
        except (SyntaxError, ValueError) as e:
            return CheckResult(FAIL, f"{path} does not parse: {e}", files=ctx.fingerprint([p]))
        kinds = {"function": (ast.FunctionDef, ast.AsyncFunctionDef), "class": (ast.ClassDef,)}
        types = kinds.get(kind, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        found = any(isinstance(n, types) and n.name == name for n in tree.body)
        return CheckResult(PASS if found else FAIL, f"{kind} {name} {'found' if found else 'NOT found'} in {path}",
                           {"structural": True}, ctx.fingerprint([p]))

    def check_mutation(self, args, ctx):
        """Mutation testing: injected faults in `source` must be caught by `cmd`. args: source, cmd, max_mutants=6, min_kill_ratio=0.5, timeout"""
        source, cmd = need(args, "source", "cmd")
        if not ctx.path(source).is_file():
            return CheckResult(FAIL, f"{source} does not exist")
        audit = ctx.config.get("audit", {})
        max_mutants = opt_int(args, "max_mutants", audit.get("mutation_max_mutants", 6), minimum=1)
        need_ratio = opt_float(args, "min_kill_ratio", audit.get("mutation_min_kill_ratio", 0.5), minimum=0)
        if need_ratio > 1:
            raise ArgError("min_kill_ratio must be between 0 and 1")
        argv = ctx.runner.normalize(cmd)
        ctx.runner.check_policy(argv)
        res = mutation.probe(ctx.root, source, argv, ctx.runner, ctx.config["workspace"]["ignore"], max_mutants,
                             opt_float(args, "timeout", minimum=0.001),
                             workers=int((ctx.config.get("audit") or {}).get("mutation_workers", 3)))
        fp = ctx.fingerprint([ctx.path(source)])
        if res["status"] == "unverifiable":
            return CheckResult(UNVERIFIABLE, res["reason"], res, fp)
        if res["status"] == "error":
            return CheckResult(ERROR, res["reason"], res, fp)
        ok = res["ratio"] >= need_ratio
        summary = f"tests caught {res['killed']}/{res['total']} injected faults (min ratio {need_ratio})"
        return CheckResult(PASS if ok else FAIL, summary, res, fp)
