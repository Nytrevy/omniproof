"""Security Verification Plugin: secrets, dangerous calls, unpinned dependencies, prompt injection."""
from __future__ import annotations

import ast
import json
import re

from ..security import find_secrets, scan_injection
from ..util import read_text
from .base import FAIL, PASS, CheckResult, Verifier, need


def _call_name(node: ast.Call) -> str:
    f = node.func
    parts = []
    while isinstance(f, ast.Attribute):
        parts.append(f.attr)
        f = f.value
    if isinstance(f, ast.Name):
        parts.append(f.id)
    return ".".join(reversed(parts))


DANGEROUS = {"eval", "exec", "os.system", "os.popen", "pickle.loads", "pickle.load", "marshal.loads",
             "subprocess.getoutput", "subprocess.getstatusoutput", "__import__", "compile"}


class SecurityVerifier(Verifier):
    name = "security"
    categories = ("security", "software", "automation", "skill")
    description = "Static security checks on produced files."

    def check_secrets(self, args, ctx):
        """No hard-coded credentials in files. args: paths (globs)"""
        (paths,) = need(args, "paths")
        files = ctx.expand(paths)
        if not files:
            return CheckResult(FAIL, f"no files matched {paths}")
        hits = []
        for f in files:
            for h in find_secrets(read_text(f)):
                hits.append({"file": ctx.rel(f), **h})
        fp = ctx.fingerprint(files)
        if hits:
            return CheckResult(FAIL, f"{len(hits)} possible secret(s) found (values redacted)", {"hits": hits[:30]}, fp)
        return CheckResult(PASS, f"no secrets in {len(files)} file(s)", {}, fp)

    def check_dangerous_calls(self, args, ctx):
        """Python files avoid eval/exec/os.system/pickle/shell=True/yaml.load without SafeLoader. args: paths, allow=[]"""
        (paths,) = need(args, "paths")
        files = [f for f in ctx.expand(paths) if f.suffix == ".py"]
        if not files:
            return CheckResult(FAIL, f"no Python files matched {paths}")
        allow = set(args.get("allow", []))
        hits = []
        for f in files:
            try:
                tree = ast.parse(read_text(f))
            except SyntaxError as e:
                hits.append({"file": ctx.rel(f), "line": e.lineno, "call": "syntax error"})
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = _call_name(node)
                kws = {k.arg: k.value for k in node.keywords}
                bad = None
                if name in DANGEROUS:
                    bad = name
                elif name.startswith("subprocess.") and isinstance(kws.get("shell"), ast.Constant) and kws["shell"].value is True:
                    bad = f"{name}(shell=True)"
                elif name in ("yaml.load",) and "Loader" not in kws:
                    bad = "yaml.load without Loader"
                elif name == "yaml.load" and "Safe" not in ast.unparse(kws.get("Loader")):
                    bad = "yaml.load with unsafe Loader"
                if bad and bad not in allow:
                    hits.append({"file": ctx.rel(f), "line": node.lineno, "call": bad})
        fp = ctx.fingerprint(files)
        if hits:
            return CheckResult(FAIL, f"{len(hits)} dangerous call(s)", {"hits": hits[:30]}, fp)
        return CheckResult(PASS, f"no dangerous calls in {len(files)} file(s)", {}, fp)

    def check_deps_pinned(self, args, ctx):
        """Dependencies are pinned to exact versions (requirements.txt '==' / package.json without ^ ~ * latest). args: path"""
        (path,) = need(args, "path")
        p = ctx.path(path)
        if not p.is_file():
            return CheckResult(FAIL, f"{path} does not exist")
        text = read_text(p)
        loose = []
        if p.name == "package.json":
            data = json.loads(text)
            for sec in ("dependencies", "devDependencies"):
                for k, v in (data.get(sec) or {}).items():
                    if not re.fullmatch(r"\d+\.\d+\.\d+([-+][\w.]+)?", str(v)):
                        loose.append(f"{k}@{v}")
        else:
            for line in text.splitlines():
                line = line.split("#")[0].strip()
                if not line or line.startswith(("-", "--")):
                    continue
                if "==" not in line and "@" not in line:
                    loose.append(line)
        fp = ctx.fingerprint([p])
        if loose:
            return CheckResult(FAIL, f"{len(loose)} unpinned dependency(ies): {loose[:10]}", {"loose": loose}, fp)
        return CheckResult(PASS, "all dependencies pinned", {}, fp)

    def check_injection(self, args, ctx):
        """Files contain no prompt-injection / verdict-forgery text aimed at agents or verifiers. args: paths"""
        (paths,) = need(args, "paths")
        files = ctx.expand(paths)
        if not files:
            return CheckResult(FAIL, f"no files matched {paths}")
        hits = []
        for f in files:
            for h in scan_injection(read_text(f)):
                hits.append({"file": ctx.rel(f), **h})
        fp = ctx.fingerprint(files)
        if hits:
            return CheckResult(FAIL, f"{len(hits)} injection pattern(s) found", {"hits": hits[:30]}, fp)
        return CheckResult(PASS, f"no injection patterns in {len(files)} file(s)", {}, fp)
