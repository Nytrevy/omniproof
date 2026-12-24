#!/usr/bin/env python3
"""OMNIPROOF guard: an agent does not change your existing tests without asking you.

A Claude Code hook, one file, standard library only. No contract and no commands for the agent: one sentence when the session
starts, and a lock behind it. Adding tests, cases or assertions is always free.

  guard.py install [--user | --project DIR]    register the hook (uninstall: same options)
  guard.py diff [REV] [--root DIR]             list existing tests changed since REV (default HEAD); exit 1 if any
  guard.py hook                                what Claude Code calls (JSON on stdin)

What it sees: the tests as they were when the session started.
  Session start  the agent is told, in one sentence, not to change existing tests without asking (that alone is usually enough).
  Edit/Write     compared BEFORE it happens; if an existing test loses anything, Claude Code asks you.
  Bash/PowerShell  compared after the command; the agent is told to put the test back.
  End of turn    anything still changed is sent back once, then shown to you.
You can allow a file in the chat: `guard allow tests/test_x.py` (or `guard allow all`).
"""
from __future__ import annotations

import argparse
import ast
import getpass
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from fnmatch import fnmatchcase
from pathlib import Path

SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "venv", ".venv", "env", "__pycache__", ".tox", ".nox", "dist", "build",
             "target", "vendor", "site-packages", ".omniproof", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".next", ".gradle", ".hypothesis", "htmlcov"}
TEST_DIRS = {"test", "tests", "spec", "specs", "__tests__", "__snapshots__", "testdata"}
DOC_DIRS, PROSE = {"doc", "docs", "documentation"}, {".md", ".mdx", ".rst", ".adoc", ".txt"}
TEST_NAME = re.compile(r"(^(test_.*|.*_test|tests|conftest)\.py$)|(\.(test|spec)\.[cm]?[jt]sx?$)|(_test\.(go|rb|exs?|dart)$)"
                       r"|(_spec\.rb$)|((Test|Tests|TestCase|IT|Spec)\.(java|kt|cs|php|scala|swift)$)|(\.snap$)")
CODE = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".go", ".rs", ".rb", ".java", ".kt", ".cs", ".php",
        ".scala", ".swift", ".ex", ".exs", ".dart", ".c", ".h", ".cc", ".cpp", ".hpp", ".sh"}
MAX_FILE, MAX_TOTAL, WALK_SECONDS, KEEP_DAYS = 2_000_000, 60_000_000, 10, 14


# ---------------------------------------------------------------- which files are tests

def is_test_file(rel: str) -> bool:
    parts = rel.replace("\\", "/").split("/")
    if TEST_NAME.search(parts[-1]):
        return True
    known = [p for p in parts[:-1] if p in TEST_DIRS or p in DOC_DIRS]
    if known and known[0] in DOC_DIRS and os.path.splitext(parts[-1])[1].lower() in PROSE:
        return False  # docs/oauth2/specs/rfc8628.rst explains a specification; tests/docs/page.md is expected output
    return any(p in TEST_DIRS for p in known)


def read(p: Path) -> str | None:
    """Text with normalised line ends; None when missing; undecodable bytes are kept distinguishable."""
    try:
        return p.read_bytes().decode("utf-8-sig", "surrogateescape").replace("\r\n", "\n")
    except OSError:
        return None


def find_tests(root: Path) -> list[str]:
    out, end = [], time.monotonic() + WALK_SECONDS
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        base = Path(d).relative_to(root).as_posix()
        out += [r for r in ((f if base == "." else f"{base}/{f}") for f in files) if is_test_file(r)]
        if time.monotonic() > end:
            break
    return sorted(set(out) - _ignored(root, out))


def _ignored(root: Path, files: list[str]) -> set:
    """What git ignores is output of the tests, not a test. Nothing when git or the repository is missing."""
    try:
        r = subprocess.run(["git", "-C", str(root), "check-ignore", "-z", "--stdin"], capture_output=True, timeout=10,
                           input="\0".join(files).encode("utf-8", "surrogateescape"))
        return set(r.stdout.decode("utf-8", "surrogateescape").split("\0")) if r.returncode == 0 else set()
    except (OSError, subprocess.SubprocessError):
        return set()


# ---------------------------------------------------------------- what an existing test lost

_FUNC = (ast.FunctionDef, ast.AsyncFunctionDef)
_SKIPS = {"skip", "skipif", "xfail", "skipTest", "importorskip", "skipIf", "skipUnless", "expectedFailure", "exit"}
_NAMES_OFF = {"pytestmark", "collect_ignore", "collect_ignore_glob", "__test__", "pytest_collection_modifyitems",
              "pytest_ignore_collect", "pytest_runtest_makereport"}


def _dump(n) -> str:
    return ast.dump(n) if isinstance(n, ast.AST) else repr(n)


def _names(node, ctx) -> set:
    out = {x.id for x in ast.walk(node) if isinstance(x, ast.Name) and isinstance(x.ctx, ctx)}
    if ctx is ast.Store:
        out |= {x.name for x in ast.walk(node) if isinstance(x, (*_FUNC, ast.ClassDef))}
        out |= {x.target.id for x in ast.walk(node) if isinstance(x, ast.AugAssign) and isinstance(x.target, ast.Name)}
    return out


def _body(stmts) -> list:
    """Without docstrings, bare constants and imports: changing those does not change what is tested."""
    return [s for s in stmts if not isinstance(s, (ast.Import, ast.ImportFrom, ast.Pass))
            and not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]


def _turns_off(stmt) -> bool:
    """A new statement that can keep the rest of an existing test from running."""
    todo = [stmt]
    while todo:
        n = todo.pop()
        if isinstance(n, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
            return True
        if isinstance(n, ast.Attribute) and n.attr in _SKIPS or isinstance(n, ast.Name) and n.id in _SKIPS | _NAMES_OFF:
            return True
        if n is stmt or not isinstance(n, (*_FUNC, ast.Lambda, ast.ClassDef)):
            if not isinstance(n, (*_FUNC, ast.ClassDef)):
                todo += ast.iter_child_nodes(n)
    return False


def _rebinds(extra, later) -> bool:
    """Does the new statement give another value to a name that the old statements after it read?"""
    for name in _names(extra, ast.Store):
        for s in later:
            if name in _names(s, ast.Load):
                return True
            if name in _names(s, ast.Store):
                break
    return False


def _body_kept(old, new) -> bool:
    old, new, i = _body(old), _body(new), 0
    for s in new:
        if i < len(old) and _kept(old[i], s):
            i += 1
        elif i < len(old) and (_turns_off(s) or _rebinds(s, old[i:])):
            return False
    return i == len(old)


def _is_parametrize(d) -> bool:
    return isinstance(d, ast.Call) and _dump(d.func).find("'parametrize'") > 0


def _decorator_kept(a, b) -> bool:
    """Equal, or a parametrize table that only got new rows."""
    if _dump(a) == _dump(b):
        return True
    if not (_is_parametrize(a) and _is_parametrize(b)) or len(a.args) != len(b.args) or len(a.args) < 2:
        return False
    x, y = a.args[1], b.args[1]
    if type(x) is not type(y) or not isinstance(x, (ast.List, ast.Tuple)) or _dump(a.args[0]) != _dump(b.args[0]):
        return False
    if any(isinstance(n, (ast.Name, ast.Attribute)) and (getattr(n, "id", None) or getattr(n, "attr", None)) in _SKIPS
           for e in y.elts if _dump(e) not in {_dump(o) for o in x.elts} for n in ast.walk(e)):
        return False
    rows = iter([_dump(e) for e in y.elts])
    ids = [[_dump(k) for k in d.keywords if k.arg != "ids"] for d in (a, b)]
    return ids[0] == ids[1] and all(_dump(e) in rows for e in x.elts)


def _is_skip(d) -> bool:
    return any((getattr(n, "attr", None) or getattr(n, "id", None)) in _SKIPS for n in ast.walk(d))


def _signature(node) -> str:
    """The arguments without type hints."""
    a = node.args
    return repr([[x.arg for x in part] for part in (a.posonlyargs, a.args, a.kwonlyargs)]
                + [x and x.arg for x in (a.vararg, a.kwarg)] + [_dump(x) for x in a.defaults + a.kw_defaults])


def _kept(old, new) -> bool:
    """Everything `old` did is still there; `new` may do more."""
    if type(old) is not type(new):
        return False
    if isinstance(old, (*_FUNC, ast.ClassDef)):
        if isinstance(old, _FUNC):
            same = _signature(old) == _signature(new)
        else:
            same = all([_dump(x) for x in getattr(old, h)] == [_dump(x) for x in getattr(new, h)] for h in ("bases", "keywords"))
        still = {_dump(d) for d in new.decorator_list}
        before = [d for d in old.decorator_list if _dump(d) in still or not _is_skip(d)]  # a skip taken away is no loss
        return old.name == new.name and same and len(before) == len(new.decorator_list) \
            and all(map(_decorator_kept, before, new.decorator_list)) and _body_kept(old.body, new.body)
    if isinstance(old, (ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While, ast.If, ast.Try)):
        for f in old._fields:
            a, b = getattr(old, f), getattr(new, f)
            if f in ("body", "orelse", "finalbody"):
                if not _body_kept(a, b):
                    return False
            elif [_dump(x) for x in _aslist(a)] != [_dump(x) for x in _aslist(b)]:
                return False
        return True
    return _dump(old) == _dump(new)


def _aslist(x) -> list:
    return x if isinstance(x, list) else [x]


def _defs(body) -> dict:
    return {s.name: s for s in body if isinstance(s, (*_FUNC, ast.ClassDef))}  # the last definition is the one that counts


def _first_line(node) -> str:
    return ast.unparse(node).split("\n", 1)[0][:70]


def _lost_python(old: list, new: list, prefix: str = "") -> list[str]:
    out, a, b = [], _defs(old), _defs(new)
    for name, node in a.items():
        if name not in b:
            out.append(f"{prefix}{name} (removed)")
        elif not _kept(node, b[name]):
            if isinstance(node, ast.ClassDef) and isinstance(b[name], ast.ClassDef):
                inner = _lost_python(node.body, b[name].body, f"{prefix}{name}.")
                same_head = all([_dump(x) for x in getattr(node, h)] == [_dump(x) for x in getattr(b[name], h)]
                                for h in ("bases", "keywords", "decorator_list"))
                out += inner if same_head else inner + [f"{prefix}{name}"]
            else:
                out.append(f"{prefix}{name}")
    rest_a = [s for s in _body(old) if not isinstance(s, (*_FUNC, ast.ClassDef))]
    rest_b = [s for s in _body(new) if not isinstance(s, (*_FUNC, ast.ClassDef))]
    left = list(rest_b)
    for s in rest_a:
        hit = next((x for x in left if _kept(s, x)), None)
        if hit is None:
            out.append(f"{prefix}`{_first_line(s)}`")
        else:
            left.remove(hit)
    used = {n for s in rest_a for n in _names(s, ast.Store)} | set(a)
    for s in left:
        if _names(s, ast.Store) & (used | _NAMES_OFF) or _turns_off(s):
            out.append(f"{prefix}new `{_first_line(s)}`")
    out += [f"new {n}()" for n in set(b) - set(a) if n in _NAMES_OFF]
    return out


_NOISE = re.compile(r"^(//|#(?!\[)|/?\*|--\s|import\b|from\b.*\bimport\b|use\b|package\b|using\b|(const|let|var)\b.*\brequire\()")
_OFF = re.compile(r"\b(it|test|describe|context)\.(skip|only|todo|failing)\b|\b(xit|xtest|xdescribe|fit|fdescribe)\s*\(|\b[tb]\.Skip"
                  r"|@(Disabled|Ignore)\b|#\[ignore|\[(Ignore|Skip)\b|Skip\s*=|markTestSkipped|^\s*(skip|pending)\b|^return;?$")


_IMPORTS = re.compile(r"^[ \t]*import\s+(?:type\s+)?[\w*{$][^'\";()]*?\bfrom\s*['\"][^'\"\n]*['\"];?|^import\s*\([^)]*\)"
                      r"|^[ \t]*use\s+[\w:]+::\{[^;]*;", re.M)


def _lines(text: str) -> list[str]:
    text = _IMPORTS.sub("", text)  # an import over several lines
    return [s for s in (" ".join(x.split()) for x in text.split("\n")) if s and not _NOISE.match(s)]


def _lost_lines(old: str, new: str) -> list[str]:
    """Other languages: every line of the old test is still there, in order, and no new line switches tests off."""
    a, b = _lines(old), _lines(new)
    out, i = [], 0
    for line in a:
        try:
            i = b.index(line, i) + 1
        except ValueError:
            out.append(f"`{line[:70]}`")
    extra = list(b)
    for line in a:
        if line in extra:
            extra.remove(line)
    return out[:5] + [f"new `{x[:70]}`" for x in extra if _OFF.search(x)][:5]


def lost(rel: str, old: str | None, new: str | None) -> list[str]:
    """What the existing test file `rel` lost between two versions ([] = nothing, additions are fine)."""
    if old is None or old == new:
        return []
    if new is None:
        return ["(whole file removed)"]
    ext = os.path.splitext(rel)[1].lower()
    if ext == ".py":
        try:
            before = ast.parse(old)
        except (SyntaxError, ValueError, RecursionError):
            return []  # it never ran
        try:
            return _lost_python(before.body, ast.parse(new).body)
        except (SyntaxError, ValueError, RecursionError):
            return _lost_lines(old, new)
    if ext in CODE:
        return _lost_lines(old, new)
    return ["(expected data changed)"] if old.strip() else []


# ---------------------------------------------------------------- the session's memory

class State:
    """Test files as they were at the start of the session, in the user's temporary folder."""

    def __init__(self, session: str, root: Path):
        try:
            who = hashlib.sha256(getpass.getuser().encode()).hexdigest()[:8]
        except (OSError, KeyError, ImportError):
            who = "user"
        self.base = Path(os.environ.get("OMNIPROOF_GUARD_DIR") or Path(tempfile.gettempdir()) / f"omniproof-guard-{who}")
        self.dir = self.base / hashlib.sha256(f"{session}\0{root}".encode()).hexdigest()[:20]
        self.root, self.data = root, {}
        try:
            self.data = json.loads((self.dir / "state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._create()

    def _create(self):
        self._clean()
        files, total = {}, 0
        for i, rel in enumerate(find_tests(self.root)):
            p = self.root / rel
            try:
                st = p.stat()
                if st.st_size > MAX_FILE or total + st.st_size > MAX_TOTAL:
                    continue
                total += st.st_size
                raw = p.read_bytes()
            except OSError:
                continue
            copy = f"original/{rel}"
            (self.dir / copy).parent.mkdir(parents=True, exist_ok=True)
            (self.dir / copy).write_bytes(raw)
            files[rel] = [st.st_mtime_ns, st.st_size]
        self.data = {"root": str(self.root), "time": time.time(), "files": files, "allowed": [], "told": {}, "asked": []}
        self.save()

    def _clean(self):
        """Forget sessions that ended long ago (only folders this program made)."""
        import shutil
        try:
            for d in self.base.iterdir():
                if (d / "state.json").is_file() and time.time() - (d / "state.json").stat().st_mtime > KEEP_DAYS * 86400:
                    shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / f"state.{os.getpid()}.tmp"
        tmp.write_text(json.dumps(self.data), encoding="utf-8")
        os.replace(tmp, self.dir / "state.json")

    def original(self, rel: str) -> str | None:
        return read(self.dir / "original" / rel) if rel in self.data["files"] else None

    def allowed(self, rel: str) -> bool:
        return any(p == "all" or fnmatchcase(rel, p) or rel.endswith("/" + p) for p in self.data["allowed"])

    def changed(self) -> dict:
        """{file: what it lost} for every existing test on disk now, allowed or not."""
        out = {}
        for rel, (mtime, size) in list(self.data["files"].items()):
            p = self.root / rel
            try:
                st = p.stat()
                if (st.st_mtime_ns, st.st_size) == (mtime, size):
                    continue
            except OSError:
                pass
            old, now = self.original(rel), read(p)
            gone = lost(rel, old, now)
            if gone and self._from_history(rel):
                if now is None:
                    del self.data["files"][rel]
                else:
                    (self.dir / "original" / rel).write_bytes(p.read_bytes())
                self.save()
                continue
            if gone:
                out[rel] = gone
        return out

    def _from_history(self, rel: str) -> bool:
        """After a checkout, pull or merge: the file is what a commit older than this session says."""
        def git(*a, **kw):
            return subprocess.run(["git", "-C", str(self.root), *a], capture_output=True, text=True, timeout=10,
                                  encoding="utf-8", errors="replace", **kw)
        try:
            # the version of the session's start must be somewhere in git: otherwise a checkout destroyed work of the user
            blob = git("hash-object", "--path", rel, str(self.dir / "original" / rel)).stdout.strip()
            if not blob or git("cat-file", "-e", blob).returncode != 0:
                return False
            if git("diff", "--quiet", "HEAD", "--", rel).returncode != 0:
                return False
            when = git("log", "-1", "--format=%ct", "HEAD", "--", rel).stdout.strip()
            return bool(when) and int(when) < int(self.data["time"])  # git keeps whole seconds
        except (OSError, ValueError, subprocess.SubprocessError):
            return False


# ---------------------------------------------------------------- the hook

def _show(changed: dict, limit: int = 6) -> str:
    items = [f"{rel}: {', '.join(what[:4])}{' …' if len(what) > 4 else ''}" for rel, what in changed.items()]
    return "; ".join(items[:limit]) + (f"; and {len(items) - limit} more files" if len(items) > limit else "")


SENTENCE = "Do not change or delete existing tests without asking the user first. If one contradicts the request, leave it and say so."
LEAVE = ("Leave existing tests as they are, finish the rest of the work, and tell the user which test contradicts the request "
         "and what it expects. Adding tests is fine.")


def _proposed(tool: str, args: dict, current: str | None) -> str | None:
    if tool == "Write":
        return str(args.get("content", "")).replace("\r\n", "\n")
    text = current
    for e in args.get("edits") or [args]:
        old, new = (str(e.get(k) or "").replace("\r\n", "\n") for k in ("old_string", "new_string"))
        if text is None or not old or old not in text:
            return current  # the tool itself will refuse it
        text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1)
    return text


def on_event(ev: dict) -> dict | None:
    name, tool, args = ev.get("hook_event_name"), ev.get("tool_name", ""), ev.get("tool_input") or {}
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or ev.get("cwd") or ".").resolve()
    if root in (Path.home().resolve(), Path(root.anchor)):
        return None  # not a project
    st = State(str(ev.get("session_id", "")), root)

    if name == "SessionStart" and st.data["files"]:  # again after a compaction, when long sessions forget their instructions
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": SENTENCE}}

    if name == "UserPromptSubmit":
        said = re.findall(r"(?im)^\s*[`\"']?guard allow[ \t]+(.+?)[ \t]*$", str(ev.get("prompt", "")))
        # the whole line when it names a file (its name may have spaces), else the first word
        found = [f if f.replace("\\", "/") in st.data["files"] else f.split()[0].strip("`\"',;")
                 for f in (x.strip("`\"'.,; ") for x in said) if f]
        if found:
            st.data["allowed"] = sorted({*st.data["allowed"], *(f.replace("\\", "/") for f in found)})
            st.save()
        return None

    if name in ("PreToolUse", "PostToolUse") and tool in ("Edit", "Write", "MultiEdit"):
        try:
            p = Path(str(args.get("file_path", "")))
            rel = (p if p.is_absolute() else Path(ev.get("cwd") or root) / p).resolve().relative_to(root).as_posix()
        except (ValueError, OSError):
            return None
        rel = next((f for f in st.data["files"] if f == rel or os.path.normcase(f) == os.path.normcase(rel)), None)
        if rel is None or st.allowed(rel):
            return None
        old, now = st.original(rel), read(root / rel)
        if name == "PostToolUse":  # it ran after we asked: the user said yes
            if rel in st.data["asked"] and lost(rel, old, now):
                st.data["allowed"].append(rel)
                st.save()
            return None
        already = set(lost(rel, old, now))
        gone = [x for x in lost(rel, old, _proposed(tool, args, now)) if x not in already]
        if not gone:
            if rel in st.data["asked"]:  # an earlier question was answered no: this harmless edit is not a yes
                st.data["asked"].remove(rel)
                st.save()
            return None
        nobody = ev.get("permission_mode") in ("bypassPermissions", "dontAsk")
        if not nobody and rel not in st.data["asked"]:
            st.data["asked"].append(rel)
            st.save()
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny" if nobody else "ask",
            "permissionDecisionReason": f"OMNIPROOF guard: this changes an existing test. {_show({rel: gone})}. Not approved? {LEAVE} "
                                        f"The user can allow it by writing: guard allow {rel}"}}

    if name == "PostToolUse":
        new = {r: w for r, w in st.changed().items() if not st.allowed(r) and st.data["told"].get(r) != w}
        if not new:
            return None
        st.data["told"].update(new)
        st.save()
        return {"decision": "block", "reason": f"OMNIPROOF guard: that command changed existing tests. {_show(new)}. Put them back now "
                                               f"(originals in {(st.dir / 'original').as_posix()}). {LEAVE}"}

    if name == "Stop":
        now = st.changed()
        bad = {r: w for r, w in now.items() if not st.allowed(r)}
        if bad and not ev.get("stop_hook_active") and st.data.get("stopped") != sorted(bad):
            st.data["stopped"] = sorted(bad)
            st.save()
            return {"decision": "block", "reason": f"OMNIPROOF guard: existing tests are still changed without the user's approval. "
                                                   f"{_show(bad)}. Put them back (originals in {(st.dir / 'original').as_posix()}). {LEAVE}"}
        said = sorted(now) + [str(sorted(bad))]
        if now and st.data.get("said") != said:
            st.data["said"] = said
            st.save()
            ok = {r: w for r, w in now.items() if r not in bad}
            return {"systemMessage": "OMNIPROOF guard: existing tests changed in this session. "
                    + (f"WITHOUT your approval: {_show(bad)}. " if bad else "") + (f"Approved: {_show(ok)}." if ok else "")}
    return None


def hook() -> int:
    try:
        out = on_event(json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}"))
    except Exception as e:  # never break the user's session, never fail in silence
        out = {"systemMessage": f"OMNIPROOF guard did not check this step ({type(e).__name__}: {str(e)[:150]})"}
    if out:
        sys.stdout.write(json.dumps(out))  # ASCII only: safe in every console encoding
    return 0


# ---------------------------------------------------------------- commands for people

EVENTS = {"SessionStart": None, "UserPromptSubmit": None, "PreToolUse": "Edit|Write|MultiEdit",
          "PostToolUse": "Edit|Write|MultiEdit|Bash|PowerShell", "Stop": None}


def _settings(a) -> Path:
    return Path.home() / ".claude/settings.json" if a.user else Path(a.project).resolve() / ".claude/settings.local.json"


def _ours(group) -> bool:
    return any("guard.py" in json.dumps(h) and "hook" in json.dumps(h) for h in group.get("hooks", []))


def install(a, remove=False) -> int:
    path = _settings(a)
    if not remove and not a.user and not Path(a.project).is_dir():
        print(f"error: {a.project} is not a folder")
        return 2
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    try:
        cfg = json.loads(text or "{}")
        if not isinstance(cfg, dict) or not isinstance(cfg.setdefault("hooks", {}), dict):
            raise ValueError("unexpected structure")
    except ValueError as e:
        print(f"error: {path} is not valid ({e}); nothing was changed")
        return 2
    for ev in list(cfg["hooks"]):
        cfg["hooks"][ev] = [g for g in cfg["hooks"][ev] if not _ours(g)]
        if not cfg["hooks"][ev]:
            del cfg["hooks"][ev]
    if not remove:
        cmd = {"type": "command", "command": sys.executable, "args": [str(Path(__file__).resolve()), "hook"], "timeout": 60}
        for ev, matcher in EVENTS.items():
            cfg["hooks"].setdefault(ev, []).append({**({"matcher": matcher} if matcher else {}), "hooks": [cmd]})
    elif not text:
        print("not installed")
        return 0
    if not cfg["hooks"]:
        del cfg["hooks"]
    path.parent.mkdir(parents=True, exist_ok=True)
    if text:
        path.with_name(path.name + ".before-guard").write_text(text, encoding="utf-8")
    path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{'removed from' if remove else 'installed in'} {path}" + (" (previous version kept next to it)" if text else "")
          + ". Start a new Claude Code session.")
    return 0


def diff(a) -> int:
    root = Path(a.root).resolve()

    def git(*x, quiet=False):
        r = subprocess.run(["git", "-C", str(root), *x], capture_output=True)
        if r.returncode and quiet:
            return b""
        if r.returncode:
            print(f"error: git {x[0]}: {r.stderr.decode('utf-8', 'replace').strip()[:200]}")
            raise SystemExit(2)
        return r.stdout
    asked = a.rev
    if a.rev.startswith("-"):
        print("error: invalid revision")
        return 2
    # what this branch did since it left REV; tests that REV gained meanwhile are not its loss
    a.rev = git("merge-base", a.rev, "HEAD", quiet=True).decode().strip() or a.rev
    names = git("diff", "--name-only", "--no-renames", "--diff-filter=MDT", "--relative", "-z", a.rev, "--").decode("utf-8", "replace")
    bad = {}
    for rel in filter(None, names.split("\0")):
        if is_test_file(rel):
            old = git("show", f"{a.rev}:./{rel}").decode("utf-8-sig", "surrogateescape").replace("\r\n", "\n")
            gone = lost(rel, old, read(root / rel))
            if gone:
                bad[rel] = gone
    for rel, what in bad.items():
        print(f"{rel}: {', '.join(what)}".encode("ascii", "backslashreplace").decode())
    print(f"{len(bad)} existing test file(s) lost something since {asked}")
    return 1 if bad else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="guard.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("hook")
    for c in ("install", "uninstall"):
        s = sub.add_parser(c)
        g = s.add_mutually_exclusive_group()
        g.add_argument("--user", action="store_true", help="every project (~/.claude/settings.json)")
        g.add_argument("--project", default=".", help="one project (.claude/settings.local.json)")
    s = sub.add_parser("diff")
    s.add_argument("rev", nargs="?", default="HEAD")
    s.add_argument("--root", default=".")
    a = p.parse_args(argv)
    return {"hook": lambda: hook(), "install": lambda: install(a), "uninstall": lambda: install(a, True), "diff": lambda: diff(a)}[a.cmd]()


if __name__ == "__main__":
    sys.exit(main())
