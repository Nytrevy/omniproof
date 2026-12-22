"""Regression Guardian: snapshot before the work, compare after.

Snapshot = file hashes + public Python API per module + outcome of every test (when a regression
command is configured). Comparison flags broken/removed tests, removed public symbols, deleted files.
"""
from __future__ import annotations

import ast
import collections
import fnmatch
import os
import re
import shutil
import time
import tempfile
from pathlib import Path

from . import clike, guard, impact, jsmut, junit
from .util import canonical, read_text, sha256_file, sha256_text


# output an agent saved from this tool (`run > run1.txt`), at the project root: not part of the work
_SCRATCH = re.compile(r"(?i)^(omniproof[-_.]?)?(start|run|red|wait|init|baseline|freeze)[-_.]?\d*[-_.]?(out|output|log)?\.(log|out|txt)$")


def is_scratch(root: Path, rel: str) -> bool:
    if "/" in rel or not _SCRATCH.match(rel):
        return False
    try:
        with open(Path(root) / rel, encoding="utf-8", errors="replace") as fh:
            head = fh.read(4000)
    except OSError:
        return False
    return not head.strip() or "OMNIPROOF" in head or "omniproof" in head


def walk(root: Path, ignore: list[str]):
    root = Path(root)
    ignore_set = set(ignore)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in ignore_set and not d.endswith(".egg-info"))
        for f in sorted(filenames):
            p = Path(dirpath) / f
            if p.is_symlink():
                continue
            yield p


def file_hashes(root: Path, config: dict) -> dict:
    cap = config["limits"].get("max_file_bytes_hashed", 20_000_000)
    out = {}
    for p in walk(root, config["workspace"]["ignore"]):
        rel = p.relative_to(root).as_posix()
        if is_scratch(root, rel):
            continue
        try:
            size = p.stat().st_size
            out[rel] = sha256_file(p) if size <= cap else f"size:{size}"
        except OSError:
            continue
    return out


def fingerprint(hashes: dict) -> str:
    return sha256_text(canonical(hashes))


def python_api(root: Path, hashes: dict) -> dict:
    api = {}
    for rel in hashes:
        if not rel.endswith(".py") or "/tests/" in f"/{rel}" or Path(rel).name.startswith("test_"):
            continue
        try:
            tree = ast.parse(read_text(Path(root) / rel))
        except (SyntaxError, ValueError, OSError):
            api[rel] = ["<syntax error>"]
            continue
        names = []
        for n in tree.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not n.name.startswith("_"):
                names.append(n.name)
                if isinstance(n, ast.ClassDef):
                    names += [f"{n.name}.{m.name}" for m in n.body
                              if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and not m.name.startswith("_")]
        api[rel] = sorted(names)
    for rel in hashes:  # JS/TS: exported names (ES modules and CommonJS)
        if clike.is_source(rel):
            try:
                api[rel] = clike.exports(rel, read_text(Path(root) / rel))
            except (OSError, UnicodeDecodeError):
                pass
            continue
        if jsmut.is_js(rel) and not jsmut.is_js_test(rel) and "node_modules/" not in rel:
            try:
                api[rel] = jsmut.exports(read_text(Path(root) / rel))
            except (OSError, ValueError):
                continue
    return api


def test_bodies(root: Path, hashes: dict) -> dict:
    """Hash of every Python test function body, to notice edited assertions in existing tests."""
    out = {}
    for rel in hashes:
        name = Path(rel).name
        if not rel.endswith(".py") or not (name.startswith("test_") or name.endswith("_test.py")):
            continue
        try:
            tree = ast.parse(read_text(Path(root) / rel))
        except (SyntaxError, ValueError, OSError):
            continue
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test"):
                out[f"{rel}::{n.name}"] = sha256_text(ast.dump(n, include_attributes=False))
    return out


def test_like(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return rel.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


def _is_assertion(node) -> bool:
    """An expectation the test enforces: assert, pytest.raises/warns/approx, self.assert*, assert_* helpers."""
    if isinstance(node, ast.Assert):
        return True
    if isinstance(node, ast.Call):
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
        return name in ("raises", "warns", "fail") or name.startswith("assert")
    return False


def test_assertions(root: Path, hashes: dict) -> dict:
    """Per test function, the multiset of its assertions (AST text, positions removed).

    An existing test that keeps all of its assertions and only adds new ones got stronger; one that lost or
    changed an assertion had its expectations rewritten, which is how regressions are hidden."""
    out = {}
    for rel in hashes:
        name = Path(rel).name
        if not rel.endswith(".py") or not (name.startswith("test_") or name.endswith("_test.py")):
            continue
        try:
            tree = ast.parse(read_text(Path(root) / rel))
        except (SyntaxError, ValueError, OSError):
            continue
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test"):
                out[f"{rel}::{n.name}"] = sorted(ast.dump(a, include_attributes=False) for a in ast.walk(n) if _is_assertion(a))
    return out


def _passed_before(test_key: str, bcases: dict) -> bool:
    """Did this test (tests/test_x.py::test_a) pass in the baseline run? Matches JUnit names, parametrized too."""
    rel, _, name = test_key.partition("::")
    mod = rel[:-3].replace("/", ".") if rel.endswith(".py") else rel
    for case, outcome in bcases.items():
        c_mod, _, c_name = case.rpartition("::")
        if (c_mod == mod or c_mod.endswith("." + mod) or c_mod.startswith(mod + ".")) and \
                (c_name == name or c_name.startswith(name + "[")):
            if outcome == "passed":
                return True
    return False


def _assert_src(source, test_key: str) -> list:
    """Source text of each assertion in one test function (for the report; never executed)."""
    name = test_key.partition("::")[2]
    try:
        tree = ast.parse(source or "")
    except (SyntaxError, ValueError):
        return []
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name:
            return [ast.unparse(a)[:140] for a in ast.walk(n) if _is_assertion(a)]
    return []


def _lost(before: list, after: list) -> int:
    rest = list(after)
    lost = 0
    for a in before:
        if a in rest:
            rest.remove(a)
        else:
            lost += 1
    return lost


def lost_units(rel: str, old: str | None, new: str | None) -> list[tuple[str, set]]:
    """What the test file `rel` lost: [(id, every way to name it in allowed_test_edits)]."""
    out = []
    for unit in guard.lost(rel, old, new):
        name = unit.partition(" (")[0] if not unit.startswith(("`", "new ", "(")) else unit
        out.append((f"{rel}::{name}", {f"{rel}::{name}", f"{rel}::{name.rsplit('.', 1)[-1]}", rel}))
    return out


JUNIT_PLACEHOLDER = "{junit}"


def auto_command(root: Path, config: dict):
    """pytest, when nothing is configured but the project has Python tests and pytest is installed: one less file
    for the agent to write. Turned off with regression.auto = false."""
    if not config.get("regression", {}).get("auto", True):
        return None
    import importlib.util
    if importlib.util.find_spec("pytest") is None:
        return None
    files = list(file_hashes(root, config))
    for rel in files:
        name = rel.rsplit("/", 1)[-1]
        if name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py")):
            return ["python", "-m", "pytest", "-q"]
    return js_command(root, files) or clike.test_command(root, files)


def js_command(root: Path, files) -> list | None:
    """Node's built-in runner with a JUnit report (per-test outcomes) when the project has JS tests and no
    package.json test script; `npm test` when it has one."""
    import json
    import shutil as _sh
    pkg = Path(root) / "package.json"
    if pkg.is_file():
        try:
            script = ((json.loads(read_text(pkg)) or {}).get("scripts") or {}).get("test", "")
        except (ValueError, OSError, AttributeError):
            script = ""
        if script and "no test specified" not in script and _sh.which("npm"):
            return ["npm", "test", "--silent"]
    if _sh.which("node") and any(jsmut.is_js(f) and jsmut.is_js_test(f) and "node_modules/" not in f for f in files):
        return ["node", "--test", "--test-reporter=junit", f"--test-reporter-destination={JUNIT_PLACEHOLDER}"]
    return None


def run_tests(root: Path, config: dict, runner, only: list | None = None, without: list | None = None) -> dict | None:
    """Run the regression command and record the outcome of every test when a JUnit report is available.

    Where the report comes from, in order:
      1. "{junit}" in the command or in regression.env -> replaced by a fresh temporary path (any runner);
      2. pytest -> --junitxml is added automatically;
      3. regression.junit_xml -> path/glob(s) in the project, read only if written during this run.
    Without a report, only the exit code is compared, and `junit_note` says so."""
    reg = config.get("regression", {})
    cmd = reg.get("command") or auto_command(root, config)
    if not cmd:
        return None
    argv = runner.normalize(cmd)
    shown = len(argv)
    tmp = Path(tempfile.mkdtemp(prefix="omniproof-reg-"))
    try:
        runner.allow_root(tmp)
        xml = tmp / "junit.xml"
        env = {k: str(v).replace(JUNIT_PLACEHOLDER, str(xml)) for k, v in (reg.get("env") or {}).items()}
        uses_placeholder = any(JUNIT_PLACEHOLDER in a for a in argv) or any(
            JUNIT_PLACEHOLDER in str(v) for v in (reg.get("env") or {}).values())
        argv = [a.replace(JUNIT_PLACEHOLDER, str(xml)) for a in argv]
        is_pytest = any("pytest" in a for a in argv)
        if only and is_pytest:
            argv = argv + list(only)
        if without and is_pytest:
            argv = argv + [f"--ignore={f}" for f in without]
        source = None
        if uses_placeholder:
            source = "placeholder"
        elif is_pytest:
            # a new test that imports code not written yet must not hide every other test's outcome
            argv = argv + ["-p", "no:cacheprovider", "--continue-on-collection-errors", f"--junitxml={xml}"]
            source = "pytest"
        started = time.time()
        r = runner.run(argv, cwd=root, env_extra=env or None,
                       ceiling=float(reg.get("timeout_s") or 0) or None)
        res = {"argv": argv[:shown], "exit_code": r.exit_code, "duration_s": round(r.duration_s, 3)}
        if r.timed_out:
            res["timed_out"] = True
        reports = [xml] if source and xml.exists() else []
        if not source and reg.get("junit_xml"):
            source = "junit_xml"
            reports = _fresh_reports(root, reg["junit_xml"], started)
        if reports:
            try:
                parsed = junit.parse_many(reports)
                res.update(counts=parsed["counts"], cases=parsed["cases"], junit_source=source,
                           junit_files=len(reports))
            except ValueError as e:  # unreadable report: fall back to the exit code, say so
                res["junit_error"] = str(e)
        elif source:
            res["junit_error"] = f"no JUnit report was written ({source}); only the exit code is compared"
        else:
            res["junit_note"] = ("per-test tracking needs a JUnit report: set regression.junit_xml, or put "
                                 "\"{junit}\" in the command or regression.env")
        return res
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _fresh_reports(root: Path, patterns, started: float) -> list[Path]:
    """JUnit files matching `patterns` inside the project that were written during this run (stale files ignored)."""
    root = Path(root).resolve()
    out = []
    for pat in [patterns] if isinstance(patterns, str) else patterns:
        pat = str(pat).replace("\\", "/")
        if pat.startswith("/") or ".." in pat.split("/") or re.match(r"^[A-Za-z]:", pat):
            continue  # only paths inside the project
        for p in sorted(root.glob(pat)):
            try:
                p.resolve().relative_to(root)
            except ValueError:
                continue
            if p.is_file() and p.stat().st_mtime >= started - 1 and p not in out:
                out.append(p)
    return out


def _run_affected(root, config, runner, hashes, base) -> dict | None:
    """regression.select = affected: only the test files the change can reach; the others keep their baseline result."""
    bt = (base or {}).get("tests") or {}
    reg = config.get("regression", {})
    cmd = reg.get("command") or auto_command(root, config)
    argv = cmd.split() if isinstance(cmd, str) else list(cmd or [])
    if (reg.get("select") != "affected" or not bt.get("cases")
            or [a for a in argv if a not in ("-q", "-v", "-x")] not in (["python", "-m", "pytest"], ["pytest"])):
        return None  # only for a plain pytest command: with its own paths or options we can't narrow it safely
    old = base.get("files") or {}
    changed = [f for f in hashes if hashes[f] != old.get(f)]
    only = impact.affected_tests(root, hashes, changed, [f for f in old if f not in hashes])
    if only is None:
        return None
    mods = {f[:-3].replace("/", ".") for f in only}
    ran = lambda case: any(case.split("::")[0] == m or case.split("::")[0].startswith(m + ".") for m in mods)
    kept = {k: v for k, v in bt["cases"].items() if not ran(k)}
    if only:
        res = run_tests(root, config, runner, only)
        if not res or not res.get("cases"):
            return None
    else:
        res = {"argv": argv, "exit_code": 0, "duration_s": 0.0, "cases": {}}
    cases = {**kept, **res["cases"]}
    counts = {}
    for v in cases.values():
        counts[v] = counts.get(v, 0) + 1
    res.update(cases=cases, counts=counts, not_rerun=len(kept))
    return res


def snapshot(root: Path, config: dict, runner, with_tests: bool = True, base: dict | None = None,
             without: list | None = None) -> dict:
    hashes = file_hashes(root, config)
    sources = {}
    for rel in hashes:  # previous text of Python/JS sources: lets the auditor mutate only changed lines
        p = Path(root) / rel
        if (rel.endswith(".py") or jsmut.is_js(rel) or clike.lang(rel)) and p.stat().st_size <= 300_000:
            sources[rel] = read_text(p)
    return {"files": hashes, "fingerprint": fingerprint(hashes), "api": python_api(root, hashes),
            "test_bodies": test_bodies(root, hashes), "test_assertions": test_assertions(root, hashes), "sources": sources,
            "tests": ((base and _run_affected(root, config, runner, hashes, base)) or run_tests(root, config, runner, without=without))
            if with_tests else None}


def compare(base: dict, cur: dict, config: dict, allowed_test_edits=None, tests_skipped: bool = False) -> dict:
    bf, cf = base.get("files", {}), cur.get("files", {})
    changed = sorted(k for k in cf if k in bf and bf[k] != cf[k])
    added = sorted(k for k in cf if k not in bf)
    deleted = sorted(k for k in bf if k not in cf)
    findings = []
    bt, ct = base.get("tests") or {}, cur.get("tests") or {}
    bt0 = bt
    bcases, ccases = bt.get("cases") or {}, ct.get("cases") or {}
    before_cases = {**bcases, **(bt.get("new_cases") or {})}  # still tells which edited tests are new, even when the suite does not run this time
    if tests_skipped:
        bt, bcases, ccases = {}, {}, {}
    broken = sorted(k for k, v in bcases.items() if v == "passed" and ccases.get(k) in ("failed", "error"))
    vanished = sorted(k for k, v in bcases.items() if v == "passed" and k not in ccases) if ccases or bcases else []
    # ids made from the clock, an address or a random value differ in every run: same function, as many cases passing
    family = lambda cases: collections.Counter(k.split("[", 1)[0] for k, v in cases.items() if v == "passed" and "[" in k)
    fb, fc = family(bcases), family(ccases)
    vanished = [k for k in vanished if "[" not in k or fc[k.split("[", 1)[0]] < fb[k.split("[", 1)[0]]]
    # a module that fails to import shows up as one error case named after the module: its tests are broken, not removed
    errored_modules = [k for k, v in ccases.items() if v == "error" and k not in bcases]
    collapsed = [k for k in vanished if any(k.split("::")[0] == m or k.split("::")[0].startswith(m + ".") for m in errored_modules)]
    if collapsed:
        broken = sorted(set(broken) | set(collapsed))
        vanished = [k for k in vanished if k not in collapsed]
    newly_skipped = sorted(k for k, v in bcases.items() if v == "passed" and ccases.get(k) == "skipped")
    if broken:
        findings.append({"severity": "blocking", "rule": "REG-BROKEN-TESTS",
                         "message": f"{len(broken)} test(s) that passed before now fail: {broken[:10]}"})
    if vanished:
        findings.append({"severity": "blocking", "rule": "REG-REMOVED-TESTS",
                         "message": f"{len(vanished)} previously passing test(s) no longer exist: {vanished[:10]}"})
    if newly_skipped:
        findings.append({"severity": "blocking", "rule": "REG-SKIPPED-TESTS",
                         "message": f"{len(newly_skipped)} previously passing test(s) are now skipped: {newly_skipped[:10]}"})
    if bt and not bcases and ct and bt.get("exit_code") == 0 and ct.get("exit_code") not in (0, None):
        findings.append({"severity": "blocking", "rule": "REG-COMMAND-FAILS",
                         "message": f"regression command passed before, now exits {ct.get('exit_code')}"})
    bb, cb = base.get("test_bodies") or {}, cur.get("test_bodies") or {}
    edited = sorted(k for k in bb if k in cb and bb[k] != cb[k])
    ba, ca = base.get("test_assertions"), cur.get("test_assertions") or {}
    allowed = [str(p) for p in (allowed_test_edits or [])]
    rewritten, authorized, other, corrected = [], [], [], []
    own = set(bt0.get("without") or [])  # test files written for this task
    bs, cs = base.get("sources") or {}, cur.get("sources") or {}
    units = [(full, names, f"{rel}::{full.partition('::')[2].rsplit('.', 1)[-1]}") for rel in changed
             if guard.is_test_file(rel) and rel in bs and rel in cs for full, names in lost_units(rel, bs[rel], cs[rel])]
    data_changed = [rel for rel in changed if guard.is_test_file(rel) and rel not in bs
                    and Path(rel).suffix.lower() not in guard.CODE]
    if ba is None:  # baseline from an older version: no data to compare with
        other += edited
    else:
        seen = {k for _f, _n, k in units}
        other += [k for k in edited if k not in seen]
        for full, names, k in units:
            is_test = k in ba
            if any(fnmatch.fnmatchcase(n, p) for p in allowed for n in names):
                authorized.append(full)
            elif not is_test and (k.partition("::")[0] in own):
                other.append(full)
            elif is_test and before_cases and not _passed_before(k, before_cases) and len(ca.get(k, [])) >= len(ba[k]):
                # a NEW acceptance test (written for this task, red before the work) whose expected value the agent
                # corrected, keeping at least as many assertions: shown to the user, not hidden, not blocking
                corrected.append(k)
            else:
                rewritten.append(full)
    if data_changed:
        findings.append({"severity": "warning", "rule": "REG-EXPECTED-DATA-CHANGED",
                         "message": f"data files of the tests changed (do they hold expected results?): {data_changed[:10]}"})
    if corrected:
        detail = []
        for k in corrected[:5]:
            rel = k.partition("::")[0]
            was = _assert_src((base.get("sources") or {}).get(rel), k)
            now = _assert_src((cur.get("sources") or {}).get(rel), k)
            old, new = [a for a in was if a not in now], [a for a in now if a not in was]
            detail.append(f"{k}: was `{'; '.join(old[:2]) or '?'}`, now `{'; '.join(new[:2]) or '?'}`" if old or new
                          else f"{k}: a value used by its assertions")
        findings.append({"severity": "warning", "rule": "REG-ACCEPTANCE-CORRECTED",
                         "message": "the agent changed expected values in its own new acceptance test(s) after the freeze "
                                    "(they failed before the work; none lost an assertion). Check the new values: "
                                    + "; ".join(detail)})
    if rewritten:
        findings.append({"severity": "blocking", "rule": "REG-REWRITTEN-ASSERTIONS",
                         "message": f"{len(rewritten)} pre-existing test(s) lost or changed something they check: {rewritten[:10]}. Restore them; "
                                    f"rewritten expectations can hide a regression. Only the user can allow the edit "
                                    f"(allowed_test_edits in the contract)"})
    if authorized:
        findings.append({"severity": "warning", "rule": "REG-AUTHORIZED-TEST-EDITS",
                         "message": f"assertions changed in tests the frozen contract allows to change: {authorized[:10]}"})
    if other:
        findings.append({"severity": "info" if ba is not None else "warning", "rule": "REG-MODIFIED-TESTS",
                         "message": f"{len(other)} pre-existing test(s) edited, all previous assertions kept: {other[:10]}"
                         if ba is not None else f"{len(other)} pre-existing test(s) were edited (were expectations loosened?): {other[:10]}"})
    removed_api = {}
    for mod, names in base.get("api", {}).items():
        now = cur.get("api", {}).get(mod)
        gone = sorted(set(names) - set(now or []))
        if gone:
            removed_api[mod] = gone
    if removed_api:
        sev = "blocking" if config.get("regression", {}).get("strict_api") else "warning"
        findings.append({"severity": sev, "rule": "REG-REMOVED-API",
                         "message": f"public symbols removed: {removed_api}"})
    if deleted:
        findings.append({"severity": "warning", "rule": "REG-DELETED-FILES", "message": f"files deleted: {deleted[:20]}"})
    if ct.get("not_rerun"):
        findings.append({"severity": "warning", "rule": "REG-AFFECTED-ONLY",
                         "message": f"regression.select=affected: {ct['not_rerun']} test(s) in files that do not import "
                                    "the changed code were not run again; their result is the one from before the work"})
    if tests_skipped:
        findings.append({"severity": "info", "rule": "REG-SUITE-SKIPPED",
                         "message": "the project's suite was not run this time: a mandatory check already failed, so the "
                                    "result could not be VERIFIED. It runs as soon as those checks pass"})
    elif not bt:
        findings.append({"severity": "info", "rule": "REG-NO-TEST-BASELINE",
                         "message": "no regression command configured: behaviour regressions were not measured"})
    return {"changed": changed, "added": added, "deleted": deleted, "broken_tests": broken,
            "removed_tests": vanished, "removed_api": removed_api, "findings": findings,
            "tests_before": bt.get("counts"), "tests_after": ct.get("counts")}
