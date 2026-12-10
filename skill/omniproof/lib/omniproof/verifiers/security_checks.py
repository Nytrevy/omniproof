"""Security Verification Plugin: secrets, dangerous calls, unpinned dependencies, prompt injection."""
from __future__ import annotations

import ast
import json
import re

from ..security import find_secrets, scan_injection
from .base import FAIL, PASS, UNVERIFIABLE, CheckResult, Verifier, need, str_list

DANGEROUS = {"eval", "exec", "os.system", "os.popen", "os.execv", "os.execl", "os.spawnl", "os.spawnv",
             "pickle.loads", "pickle.load", "marshal.loads", "marshal.load", "shelve.open",
             "subprocess.getoutput", "subprocess.getstatusoutput", "__import__", "compile",
             "builtins.eval", "builtins.exec"}
SHELL_CAPABLE = {"subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output",
                 "subprocess.Popen"}


def _aliases(tree: ast.AST) -> dict[str, str]:
    """Local name -> fully qualified name for imports (`import subprocess as sp`, `from os import system`)."""
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for a in node.names:
                if a.name != "*":
                    out[a.asname or a.name] = f"{node.module}.{a.name}"
    return out


def _call_name(node: ast.Call, aliases: dict[str, str] | None = None) -> str:
    f = node.func
    parts = []
    while isinstance(f, ast.Attribute):
        parts.append(f.attr)
        f = f.value
    if isinstance(f, ast.Name):
        parts.append((aliases or {}).get(f.id, f.id))
    return ".".join(reversed(parts))


def _truthy_const(node) -> bool:
    return isinstance(node, ast.Constant) and bool(node.value) is True


class SecurityVerifier(Verifier):
    name = "security"
    categories = ("security", "software", "automation", "skill")
    description = "Static security checks on produced files."

    def check_secrets(self, args, ctx):
        """No hard-coded credentials in files. args: paths (globs)"""
        need(args, "paths")
        files = ctx.expand(args["paths"])
        if not files:
            return CheckResult(FAIL, f"no files matched {args['paths']}")
        hits = []
        for f in files:
            for h in find_secrets(ctx.read(f)):
                hits.append({"file": ctx.rel(f), **h})
        fp = ctx.fingerprint(files)
        if hits:
            return CheckResult(FAIL, f"{len(hits)} possible secret(s) found (values redacted)", {"hits": hits[:30]}, fp)
        return CheckResult(PASS, f"no secrets in {len(files)} file(s)", {}, fp)

    def check_dangerous_calls(self, args, ctx):
        """Python files avoid eval/exec/os.system/pickle/shell=True/yaml.load without SafeLoader (import aliases resolved). args: paths, allow=[]"""
        need(args, "paths")
        files = [f for f in ctx.expand(args["paths"]) if f.suffix == ".py"]
        if not files:
            return CheckResult(FAIL, f"no Python files matched {args['paths']}")
        allow = set(str_list(args, "allow"))
        hits = []
        for f in files:
            try:
                tree = ast.parse(ctx.read(f))
            except (SyntaxError, ValueError) as e:
                hits.append({"file": ctx.rel(f), "line": getattr(e, "lineno", 0), "call": "does not parse"})
                continue
            aliases = _aliases(tree)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = _call_name(node, aliases)
                kws = {k.arg: k.value for k in node.keywords}
                bad = None
                if name in DANGEROUS:
                    bad = name
                elif (name in SHELL_CAPABLE or name.startswith("subprocess.")) and _truthy_const(kws.get("shell")):
                    bad = f"{name}(shell=True)"
                elif name == "yaml.load":
                    loader = kws.get("Loader") or (node.args[1] if len(node.args) > 1 else None)
                    if loader is None:
                        bad = "yaml.load without Loader"
                    elif "Safe" not in ast.unparse(loader):
                        bad = "yaml.load with unsafe Loader"
                elif name in ("yaml.unsafe_load", "yaml.full_load"):
                    bad = name
                if bad and bad not in allow:
                    hits.append({"file": ctx.rel(f), "line": node.lineno, "call": bad})
        fp = ctx.fingerprint(files)
        if hits:
            return CheckResult(FAIL, f"{len(hits)} dangerous call(s)", {"hits": hits[:30]}, fp)
        return CheckResult(PASS, f"no dangerous calls in {len(files)} file(s)", {}, fp)

    def check_deps_pinned(self, args, ctx):
        """Dependencies pinned to exact versions: requirements*.txt ('==', VCS/URL only with a commit or hash) or package.json (no ^ ~ * ranges, tags or URLs). args: path"""
        (path,) = need(args, "path")
        p, text = ctx.read_file(path)
        if p is None:
            return CheckResult(FAIL, f"{path} does not exist")
        fp = ctx.fingerprint([p])
        loose = []
        if p.name == "package.json":
            try:
                data = json.loads(text)
            except json.JSONDecodeError as e:
                return CheckResult(FAIL, f"package.json is not valid JSON: {e}", {}, fp)
            for sec in ("dependencies", "devDependencies", "optionalDependencies"):
                for k, v in (data.get(sec) or {}).items():
                    if not re.fullmatch(r"\d+\.\d+\.\d+([-+][\w.]+)?", str(v)):
                        loose.append(f"{k}@{v}")
        elif p.suffix == ".txt" or p.name.startswith("requirements"):
            for raw in text.splitlines():
                line = re.split(r"\s#", raw)[0].strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith(("-r", "--requirement", "-c", "--constraint", "--index-url", "--extra-index-url",
                                    "--hash", "--find-links", "-f", "--trusted-host")):
                    continue
                if line.startswith(("-e", "--editable")):
                    loose.append(line)  # editable installs track a working tree, never a fixed version
                elif " @ " in line or "://" in line:
                    if not re.search(r"@[0-9a-f]{7,40}\b|#sha256=[0-9a-f]{64}|--hash=sha256:", line):
                        loose.append(line)
                elif not re.search(r"===?\s*[\w.+!-]+\s*(;|$|\s)", line) or re.search(r"==\s*[\w.]*\*", line):
                    loose.append(line)
        else:
            return CheckResult(UNVERIFIABLE, f"{p.name}: only requirements*.txt and package.json are supported", {}, fp)
        if loose:
            return CheckResult(FAIL, f"{len(loose)} unpinned dependency(ies): {loose[:10]}", {"loose": loose}, fp)
        return CheckResult(PASS, "all dependencies pinned", {}, fp)

    def check_injection(self, args, ctx):
        """Files contain no prompt-injection / verdict-forgery text aimed at agents or verifiers. args: paths"""
        need(args, "paths")
        files = ctx.expand(args["paths"])
        if not files:
            return CheckResult(FAIL, f"no files matched {args['paths']}")
        hits = []
        for f in files:
            for h in scan_injection(ctx.read(f)):
                hits.append({"file": ctx.rel(f), **h})
        fp = ctx.fingerprint(files)
        if hits:
            return CheckResult(FAIL, f"{len(hits)} injection pattern(s) found", {"hits": hits[:30]}, fp)
        return CheckResult(PASS, f"no injection patterns in {len(files)} file(s)", {}, fp)
