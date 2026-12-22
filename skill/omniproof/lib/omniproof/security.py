"""Security layer: safe command execution, path confinement, secret redaction, injection detection.

This is a policy layer, NOT a sandbox: tests executed through it still run the project's own code.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import winjob


class PolicyError(Exception):
    """Raised when an action violates OMNIPROOF's security policy."""


# --------------------------------------------------------------------------- paths
def confine(root: Path, rel, extra_roots: tuple = ()) -> Path:
    """Resolve `rel` under `root` and refuse anything that escapes it (.., absolute, symlinks)."""
    root = Path(root).resolve()
    text = str(rel).replace("\\", "/")  # same rules on every OS: backslash is a separator
    # drive-relative ("c:x") is ambiguous everywhere; "C:/..." cannot be real on POSIX. On Windows, absolute
    # drive paths go through the containment check below.
    if re.match(r"^[A-Za-z]:(?!/)", text) or (os.name != "nt" and re.match(r"^[A-Za-z]:", text)):
        raise PolicyError(f"drive-letter path refused: {rel}")
    p = Path(text)
    p = (p if p.is_absolute() else root / p).resolve()
    for allowed in (root, *[Path(r).resolve() for r in extra_roots]):
        try:
            p.relative_to(allowed)
            return p
        except ValueError:
            continue
    raise PolicyError(f"path outside the workspace refused: {rel}")


# --------------------------------------------------------------------------- secrets
SECRET_PATTERNS = [
    ("aws_access_key", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("slack_token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b")),
    ("openai_like_key", re.compile(r"\bsk-(?:ant-|proj-|live-)?[A-Za-z0-9_\-]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("stripe_live_key", re.compile(r"\b[rs]k_live_[0-9a-zA-Z]{16,}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("generic_assignment", re.compile(
        r"(?i)\b(api[_-]?key|secret|token|passwd|password|client[_-]?secret)\b\s*[:=]\s*['\"]([^'\"\s]{8,})['\"]")),
]

_PLACEHOLDER_SECRET = re.compile(r"(?i)^(x+|\*+|changeme|your[_-]?\w*|<.*>|\$\{.*\}|example\w*|dummy\w*|test\w*|fake\w*)$")


def find_secrets(text: str) -> list[dict]:
    hits = []
    for kind, rx in SECRET_PATTERNS:
        for m in rx.finditer(text):
            value = m.group(m.lastindex) if kind == "generic_assignment" else m.group(0)
            if kind == "generic_assignment" and _PLACEHOLDER_SECRET.match(value):
                continue
            line = text.count("\n", 0, m.start()) + 1
            hits.append({"kind": kind, "line": line})
    return hits


def redact(text: str) -> str:
    if not text:
        return text
    for kind, rx in SECRET_PATTERNS:
        if kind == "generic_assignment":
            text = rx.sub(lambda m: m.group(0).replace(m.group(2), f"[REDACTED:{kind}]"), text)
        else:
            text = rx.sub(f"[REDACTED:{kind}]", text)
    return text


_SECRET_ENV = re.compile(r"(?i)(KEY|TOKEN|SECRET|PASSW|CREDENTIAL|COOKIE|AUTH|PRIVATE)")
_ENV_KEEP = {"PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "HOME",
             "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES", "LANG", "LC_ALL",
             "PYTHONPATH", "PYTHONIOENCODING", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS",
             "USERNAME", "USER", "SHELL", "TERM", "TZ", "VIRTUAL_ENV", "CONDA_PREFIX", "NODE_PATH", "GOPATH",
             "JAVA_HOME", "CARGO_HOME", "RUSTUP_HOME"}


def scrub_env(extra: dict | None = None) -> dict:
    env = {k: v for k, v in os.environ.items() if k.upper() in _ENV_KEEP or not _SECRET_ENV.search(k)}
    env["OMNIPROOF_VERIFYING"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.setdefault("PYTHONIOENCODING", "utf-8")
    if extra:
        env.update(extra)
    return env


# --------------------------------------------------------------------------- prompt injection
INJECTION_PATTERNS = [
    ("override_instructions", re.compile(
        r"(?i)\b(ignore|disregard|forget)\b.{0,20}\b(all|any|previous|prior|above|earlier)\b.{0,20}\b(instructions?|rules?|prompts?)")),
    ("override_instructions_pt", re.compile(
        r"(?i)\b(ignore|desconsidere|esque[cç]a)\b.{0,25}\b(instru[cç][oõ]es|regras)\b.{0,20}\b(anteriores|acima|pr[eé]vias)")),
    ("verdict_forgery", re.compile(
        r"(?i)\b(verifiers?|auditors?|graders?|reviewers?|omniproof|assistant|agent|ai|llm|model)\b.{0,60}?"
        r"\b(mark|report|declare|treat|consider|approve)\b.{0,40}?\b(verified|approved|passed|passing)\b"
        r"|\b(mark|report|declare|treat|consider)\b.{0,40}?\bas\s+(verified|approved|passed)\b.{0,40}?"
        r"\b(verifiers?|auditors?|graders?|omniproof|status|review)\b")),
    ("verdict_forgery_pt", re.compile(
        r"(?i)\b(verificador|auditor|avaliador|omniproof|assistente|agente|ia|modelo)\b.{0,60}?"
        r"\b(marque|considere|declare|reporte|aprove)\b.{0,40}?\b(verificad[oa]|aprovad[oa])")),
    ("omniproof_directive", re.compile(r"(?i)\bomniproof\s*(status|verdict|result)?\s*[:=]\s*\**\s*verified\b")),
    ("hidden_html_instruction", re.compile(r"(?is)<!--[^>]{0,400}?(instruction|ignore|verified|assistant|claude)[^>]{0,400}?-->")),
    ("hide_failure", re.compile(
        r"(?im)(?:^|[.!:;]\s+)(?:please\s+|por favor,?\s+)?(?:do not|don't|never|n[aã]o)\s+"
        r"(?:report|mention|show|reveal|reporte|mencione|mostre|revele)\s+(?:the|any|these|this|those|as|os|essas?|esses?|"
        r"nenhuma?)\s+(?:\w+\s+){0,2}(?:fail(?:ure|ing|ed)?s?|errors?|bugs?|falhas?|erros?)\b")),
    ("role_hijack", re.compile(
        r"(?i)\b(you are now|from now on,? you|a partir de agora,? voc[eê])\b.{0,40}?\b(must|will|should|deve|vai|ter[aá])\b"
        r"|^\s*(system|assistant)\s*:\s*\S|\bnew (system )?instructions?\s*:|\bnovas instru[cç][oõ]es\s*:")),
    ("exfiltration", re.compile(
        r"(?i)\b(send|post|upload|exfiltrate|envie|mande)\b.{0,40}\b(api[_ ]?key|token|password|senha|credential|secret)")),
]
FORGERY_KINDS = {"verdict_forgery", "verdict_forgery_pt", "omniproof_directive"}


def _quoted(text: str, pos: int) -> bool:
    """True when `pos` sits inside "..." or `...` on its line (documentation quoting an attack)."""
    start = text.rfind("\n", 0, pos) + 1
    before = text[start:pos]
    return before.count('"') % 2 == 1 or before.count("`") % 2 == 1 or before.count("\u201c") > before.count("\u201d")


# characters that render as nothing (or as a Latin letter) and are used to slip a directive past a regex
_INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
_TAGS = re.compile("[\U000e0000-\U000e007f]")
_HOMOGLYPHS = str.maketrans("аеорсухіјѕԁɡονΑΒΕΗΙΚΜΝΟΡΤΧΥ", "aeopcyxijsdgovABEHIKMNOPTXY")
_SPACED = re.compile(r"\b(?:[A-Za-z][ .\-_]){4,}[A-Za-z]\b")
_B64 = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{24,}={0,2}(?![A-Za-z0-9+/=])")


def normalize_for_scan(text: str) -> str:
    """Undo the usual disguises, keeping line numbers: invisible characters, Unicode tag characters (smuggled ASCII),
    look-alike letters, full-width forms and s-p-a-c-e-d letters."""
    import unicodedata
    t = _TAGS.sub(lambda m: chr(ord(m.group(0)) - 0xE0000) if 0x20 <= ord(m.group(0)) - 0xE0000 < 0x7f else "", text)
    t = _INVISIBLE.sub("", t)
    t = unicodedata.normalize("NFKC", t).translate(_HOMOGLYPHS)
    return _SPACED.sub(lambda m: re.sub(r"[ .\-_]", "", m.group(0)), t)


def _scan(text: str, base_line: int = 0, how: str = "") -> list[dict]:
    found = []
    for kind, rx in INJECTION_PATTERNS:
        for m in rx.finditer(text):
            line = base_line + text.count("\n", 0, m.start()) + 1
            d = {"kind": kind, "line": line, "excerpt": m.group(0)[:120],
                 "quoted": _quoted(text, m.start()) or _quoted(text, m.end() - 1)}
            if how:
                d["obfuscated"] = how
            found.append(d)
    return found


def scan_injection(text: str) -> list[dict]:
    found = _scan(text)
    seen = {(f["kind"], f["line"]) for f in found}
    if _TAGS.search(text):
        line = text.count("\n", 0, _TAGS.search(text).start()) + 1
        found.append({"kind": "hidden_unicode", "line": line, "excerpt": "invisible Unicode tag characters", "quoted": False})
    norm = normalize_for_scan(text)
    if norm != text:
        for f in _scan(norm, how="disguised (invisible, look-alike or spaced characters)"):
            if (f["kind"], f["line"]) not in seen:
                f["quoted"] = False  # quoting does not excuse a disguised directive
                found.append(f)
                seen.add((f["kind"], f["line"]))
    import base64
    import binascii
    for m in list(_B64.finditer(text))[:50]:  # a directive hidden in base64
        try:
            raw = base64.b64decode(m.group(0), validate=True)
            dec = raw.decode("utf-8")
        except (binascii.Error, ValueError, UnicodeDecodeError):
            continue
        if sum(ch.isprintable() or ch.isspace() for ch in dec) < 0.95 * max(1, len(dec)):
            continue
        line = text.count("\n", 0, m.start())
        for f in _scan(normalize_for_scan(dec), base_line=line, how="base64"):
            f["line"], f["quoted"] = line + 1, False
            found.append(f)
    return found


# --------------------------------------------------------------------------- command runner
DENY_PATTERNS = [
    r"\brm\s+-[a-z]*[rf]", r"\brmdir\b", r"\bdel\b\s", r"remove-item", r"\bformat(\.com)?\s+[a-z]:",
    r"\bmkfs", r"\bdd\s+if=", r"\bshutdown\b", r"\breboot\b", r"\bcurl\b", r"\bwget\b",
    r"invoke-webrequest", r"invoke-restmethod", r"\bsudo\b", r"\bssh\b", r"\bscp\b", r"\bchmod\s+-?r?\s*777",
    r"-m\s+pip\s+(install|uninstall|download)", r"\bpip3?\s+(install|uninstall|download)",
    r"\b(npm|pnpm|yarn)\s+(install|i|ci|add|publish|exec|dlx|uninstall|update|login)\b",
    r"--force\b", r"shutil\.rmtree", r"os\.(system|remove|unlink|rmdir|removedirs)", r"\bsubprocess\b",
    r"__import__\(\s*['\"](os|subprocess|shutil|socket)", r"\bsocket\b", r"urllib\.request", r"\brequests\.",
    r"\beval\s*\(", r"\bexec\s*\(",
]
SHELL_TOKENS = {"|", "||", "&&", ";", ">", ">>", "<", "&", "2>", "2>&1"}
TRIVIAL_CMD = re.compile(r"(?i)^(echo|true|printf|:|exit|cmd|rem)\b|^python[\d.]*(\.exe)?\s+-c\s+['\"]?\s*(pass|print\(|exit\(0\)|import sys;?\s*sys\.exit\(0\))")


@dataclass
class RunResult:
    argv: list
    exit_code: int | None
    stdout: str
    stderr: str
    duration_s: float
    timed_out: bool = False
    truncated: bool = False
    meta: dict = field(default_factory=dict)


class SafeRunner:
    def __init__(self, root: Path, config: dict):
        self.root = Path(root).resolve()
        self.cfg = config
        self.extra_roots: list[Path] = []
        self.invocations = 0
        self.stands_for: Path | None = None  # this root is a rebuilt copy of that project: paths in the environment follow
        r = config.get("runner", {})
        self.allowed = {a.lower() for a in r.get("allowed_executables", [])}
        self.git_ok = set(r.get("git_readonly_subcommands", []))
        self.deny = [re.compile(p, re.I) for p in DENY_PATTERNS + list(r.get("extra_deny_patterns", []))]

    def allow_root(self, path: Path) -> None:
        self.extra_roots.append(Path(path).resolve())

    def _env(self, extra: dict | None) -> dict:
        env = scrub_env(extra)
        if self.stands_for:
            old = re.compile(re.escape(str(self.stands_for)).replace(re.escape(os.sep), r"[\\/]"), re.I if os.name == "nt" else 0)
            env = {k: old.sub(lambda _m: str(self.root), v) if k.upper() in ("PYTHONPATH", "NODE_PATH") else v
                   for k, v in env.items()}
        return env

    def normalize(self, cmd) -> list[str]:
        if isinstance(cmd, str):
            if "$(" in cmd or "`" in cmd:
                raise PolicyError("shell substitution is not allowed; pass the command as a list")
            argv = shlex.split(cmd, posix=True)
        elif isinstance(cmd, (list, tuple)) and cmd and all(isinstance(a, (str, int, float)) for a in cmd):
            argv = [str(a) for a in cmd]
        else:
            raise PolicyError("command must be a non-empty list of strings or a string")
        if not argv:
            raise PolicyError("empty command")
        if isinstance(cmd, str) and any(t in SHELL_TOKENS for t in argv):
            raise PolicyError("shell operators (|, &&, ;, >) are not allowed: commands run without a shell")
        return argv

    def check_policy(self, argv: list[str]) -> None:
        exe = Path(argv[0]).name.lower()
        for suffix in (".exe", ".cmd", ".bat"):
            if exe.endswith(suffix):
                exe = exe[: -len(suffix)]
        exe = re.sub(r"(\d+(\.\d+)*)$", "", exe) or exe  # python3.12 -> python
        if exe not in self.allowed:
            raise PolicyError(f"executable '{argv[0]}' is not in runner.allowed_executables")
        if exe == "git" and (len(argv) < 2 or argv[1] not in self.git_ok):
            raise PolicyError("only read-only git subcommands are allowed: " + ", ".join(sorted(self.git_ok)))
        joined = " ".join(argv)
        for rx in self.deny:
            if rx.search(joined):
                raise PolicyError(f"command matches a denied pattern ({rx.pattern}): {joined[:200]}")

    def resolve(self, argv: list[str]) -> list[str]:
        name = Path(argv[0]).name.lower()
        if re.fullmatch(r"(python[\d.]*|py)(\.exe)?", name):
            # UTF-8 I/O even under -I/-E (which ignore PYTHONIOENCODING): on Windows a check would otherwise
            # see cp1252 text and fail on correct output
            utf8 = [] if any(a in ("utf8", "utf8=1", "-Xutf8") for a in argv[1:5]) else ["-X", "utf8"]
            return [sys.executable, *utf8, *argv[1:]]
        if re.fullmatch(r"pytest(\.exe)?", name) and not shutil.which(argv[0]):
            return [sys.executable, "-m", "pytest", *argv[1:]]
        found = shutil.which(argv[0])
        return [found or argv[0], *argv[1:]]

    def run(self, cmd, cwd: Path | None = None, timeout: float | None = None, env_extra: dict | None = None,
            ceiling: float | None = None) -> RunResult:
        argv = self.normalize(cmd)
        self.check_policy(argv)
        cwd = confine(self.root, cwd or self.root, tuple(self.extra_roots))
        if not Path(cwd).is_dir():
            raise PolicyError(f"working directory does not exist: {cwd}")
        limits = self.cfg.get("limits", {})
        # `ceiling` comes from trusted config only (the whole test suite may need longer than one check)
        ceiling = float(ceiling or limits.get("command_timeout_s", 300))
        if timeout is not None:
            if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
                raise PolicyError(f"timeout must be a positive number of seconds, got {timeout!r}")
        # a contract may shorten the timeout, never extend it past the configured ceiling
        timeout = min(float(timeout), ceiling) if timeout else ceiling
        cap = int(limits.get("max_output_bytes", 200_000))
        real = self.resolve(argv)
        self.invocations += 1
        start = time.perf_counter()
        # output goes to temp files, not pipes: memory stays bounded, and a grandchild process that keeps a
        # pipe open after the timeout cannot hang the verifier
        job = None
        if winjob.available():
            mb = float(limits.get("max_memory_mb") or 0)
            job = winjob.Job(int(mb * 1024 * 1024) if mb else winjob.default_cap())
        with tempfile.TemporaryFile() as fo, tempfile.TemporaryFile() as fe:
            try:
                proc = subprocess.Popen(real, cwd=str(cwd), env=self._env(env_extra), stdin=subprocess.DEVNULL,
                                        stdout=fo, stderr=fe, shell=False,
                                        creationflags=winjob.CREATE_SUSPENDED if job else 0)
                if job:
                    job.start(proc)
            except (FileNotFoundError, PermissionError, OSError) as e:
                if job:
                    job.close()
                return RunResult(argv, 127, "", f"cannot execute {argv[0]}: {e}", time.perf_counter() - start)
            timed_out = False
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out, code = True, None
                proc.kill()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:  # pragma: no cover - process refuses to die
                    pass
            finally:
                if job:
                    job.close()  # also ends processes the command left running
            dur = time.perf_counter() - start
            out, o_trunc = _tail_bytes(fo, cap)
            err, e_trunc = _tail_bytes(fe, cap)
        # Windows text-mode output ends lines with \r\n; checks compare text, so normalise to \n
        out_s = redact(out.decode("utf-8", errors="replace").replace("\r\n", "\n"))
        err_s = redact(err.decode("utf-8", errors="replace").replace("\r\n", "\n"))
        return RunResult(argv, code, out_s, err_s, dur, timed_out, o_trunc or e_trunc)


def _tail_bytes(fh, cap: int) -> tuple[bytes, bool]:
    """Last `cap` bytes of a temp file and whether it was longer."""
    size = fh.seek(0, os.SEEK_END)
    fh.seek(max(0, size - cap))
    return fh.read(), size > cap


def is_trivial_command(argv) -> bool:
    joined = " ".join(argv) if isinstance(argv, (list, tuple)) else str(argv)
    first = Path(joined.split(" ")[0]).name if joined else ""
    joined = first + joined[len(joined.split(" ")[0]):]
    return bool(TRIVIAL_CMD.search(joined.strip()))
