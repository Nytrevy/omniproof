"""Code Verification Plugin: runs tests/commands and inspects source files."""
from __future__ import annotations

import ast
import re
import shutil
import tempfile
from pathlib import Path

from .. import junit, mutation
from ..security import is_trivial_command
from ..util import read_text, tail
from .base import ERROR, FAIL, PASS, UNVERIFIABLE, ArgError, CheckResult, Verifier, need


def _as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


class CodeVerifier(Verifier):
    name = "code"
    categories = ("software", "automation", "skill", "security")
    description = "Executes tests/commands and inspects source code."

    def check_command(self, args, ctx):
        """Run a command (no shell) and check exit code / output. args: cmd, expect_exit=0, stdout_contains, stdout_not_contains, stdout_regex, cwd, timeout"""
        (cmd,) = need(args, "cmd")
        r = ctx.runner.run(cmd, cwd=ctx.path(args.get("cwd", ".")), timeout=args.get("timeout"))
        out = r.stdout + "\n" + r.stderr
        problems = []
        expect = args.get("expect_exit", 0)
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
        if args.get("stdout_regex") and not re.search(args["stdout_regex"], out, re.M):
            problems.append(f"output does not match /{args['stdout_regex']}/")
        data = {"argv": r.argv, "exit_code": r.exit_code, "duration_s": round(r.duration_s, 3),
                "stdout_tail": tail(r.stdout, 1500), "stderr_tail": tail(r.stderr, 800),
                "trivial_command": is_trivial_command(r.argv)}
        if problems:
            return CheckResult(FAIL, "; ".join(problems), data)
        return CheckResult(PASS, f"exit {r.exit_code} as expected", data)

    def check_pytest(self, args, ctx):
        """Run pytest with JUnit capture; fail on failures/errors, too few tests or (by default) skipped tests. args: args=[], min_tests=1, allow_skipped=false, cwd"""
        tmp = Path(tempfile.mkdtemp(prefix="omniproof-junit-"))
        try:
            xml = tmp / "junit.xml"
            ctx.runner.allow_root(tmp)
            cmd = ["python", "-m", "pytest", *[str(a) for a in _as_list(args.get("args"))],
                   "-q", "-p", "no:cacheprovider", f"--junitxml={xml}"]
            r = ctx.runner.run(cmd, cwd=ctx.path(args.get("cwd", ".")), timeout=args.get("timeout"))
            data = {"argv": r.argv, "exit_code": r.exit_code, "duration_s": round(r.duration_s, 3),
                    "stdout_tail": tail(r.stdout, 1500), "test_runner": "pytest"}
            if not xml.exists():
                return CheckResult(ERROR, f"pytest produced no JUnit report (exit {r.exit_code})", data)
            parsed = junit.parse(xml)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        c = parsed["counts"]
        data.update(counts=c, cases=dict(list(parsed["cases"].items())[:300]))
        executed = c["tests"] - c["skipped"]
        problems = []
        if c["failed"] or c["error"]:
            bad = [k for k, v in parsed["cases"].items() if v in ("failed", "error")][:10]
            problems.append(f"{c['failed']} failed, {c['error']} errors: {bad}")
        if executed < int(args.get("min_tests", 1)):
            problems.append(f"only {executed} test(s) actually executed (min {args.get('min_tests', 1)})")
        if c["skipped"] and not args.get("allow_skipped", False):
            problems.append(f"{c['skipped']} test(s) skipped")
        if r.exit_code not in (0,) and not problems:
            problems.append(f"pytest exit code {r.exit_code}")
        if problems:
            return CheckResult(FAIL, "; ".join(problems), data)
        return CheckResult(PASS, f"{executed} tests executed, all passed", data)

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
        content = read_text(p)
        if "regex" in args:
            found = re.search(args["regex"], content, re.M) is not None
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
                ast.parse(read_text(f), filename=str(f))
            except SyntaxError as e:
                errors.append(f"{ctx.rel(f)}:{e.lineno}: {e.msg}")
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
        try:
            tree = ast.parse(read_text(p))
        except SyntaxError as e:
            return CheckResult(FAIL, f"{path} has a syntax error: {e}", files=ctx.fingerprint([p]))
        kind = args.get("kind", "any")
        kinds = {"function": (ast.FunctionDef, ast.AsyncFunctionDef), "class": (ast.ClassDef,)}
        types = kinds.get(kind, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        found = any(isinstance(n, types) and n.name == name for n in tree.body)
        return CheckResult(PASS if found else FAIL, f"{kind} {name} {'found' if found else 'NOT found'} in {path}",
                           {"structural": True}, ctx.fingerprint([p]))

    def check_mutation(self, args, ctx):
        """Mutation testing: injected faults in `source` must be caught by `cmd`. args: source, cmd, max_mutants=6, min_kill_ratio=0.5"""
        source, cmd = need(args, "source", "cmd")
        ctx.path(source)
        audit = ctx.config.get("audit", {})
        res = mutation.probe(ctx.root, source, ctx.runner.normalize(cmd), ctx.runner,
                             ctx.config["workspace"]["ignore"], int(args.get("max_mutants", audit.get("mutation_max_mutants", 6))),
                             args.get("timeout"))
        fp = ctx.fingerprint([ctx.path(source)])
        if res["status"] == "unverifiable":
            return CheckResult(UNVERIFIABLE, res["reason"], res, fp)
        if res["status"] == "error":
            return CheckResult(ERROR, res["reason"], res, fp)
        need_ratio = float(args.get("min_kill_ratio", audit.get("mutation_min_kill_ratio", 0.5)))
        ok = res["ratio"] >= need_ratio
        summary = f"tests caught {res['killed']}/{res['total']} injected faults (min ratio {need_ratio})"
        return CheckResult(PASS if ok else FAIL, summary, res, fp)
