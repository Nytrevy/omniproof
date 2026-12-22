"""Adversarial Auditor.

Its only job is to find reasons the result is WRONG. It recomputes from the raw ledger and the
workspace; it never reads verifier verdicts as approval and it never emits a "pass". Its output is a
list of findings: blocking (prevents VERIFIED), warning, info.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from . import differential, mutation, regression as _reg
from .contract import contract_hash, weakening
from .evidence import counts_as_proof
from .security import FORGERY_KINDS, is_trivial_command, scan_injection
from .util import read_text, sha256_file

BEHAVIOUR = re.compile(
    r"(?i)\b(implement\w*|fix\w*|correct\w*|corrig\w*|calculat\w*|calcul\w*|comput\w*|return\w*|retorn\w*|"
    r"handle\w*|trat\w*|support\w*|suport\w*|work\w*|funcion\w*|behav\w*|comport\w*|validat\w*|valid\w*|"
    r"pars\w*|convert\w*|sort\w*|orden\w*|filter\w*|filtr\w*|process\w*|must not crash|raise\w*|lan[cç]\w*)\b")
STRUCTURAL_TYPES = {("code", "file_exists"), ("code", "file_contains"), ("code", "python_syntax"),
                    ("code", "python_symbol"), ("document", "length"), ("document", "sections"),
                    ("document", "no_placeholders")}
TEST_RUNNER = re.compile(r"(?i)pytest|unittest|jest|vitest|mocha|go test|cargo test|npm (run )?test|mvn test|gradle test|dotnet test|rspec|phpunit")


_EXC = r"((?:[A-Za-z_]\w*\.)*[A-Z]\w*(?:Error|Exception|Exit|Interrupt))"
_RAISE_VERB = re.compile(r"(?i:\b(?:raise[sd]?|raising|throw[sn]?|throwing|lan[çc]a[rm]?|lan[çc]ar|levanta[rm]?|dispara[rm]?))"
                         r"\s+(?i:(?:an?|the|um|uma|o|a)\s+)?" + _EXC)
_RAISED = re.compile(_EXC + r"\s+(?i:(?:is|must be|should be|will be|gets|é|deve ser|será)\s+(?:raised|thrown|lan[çc]ad[oa]))")
_MORE = re.compile(r"\s*(?i:,|or|and|ou|e|/)\s*" + _EXC)
_NEG = re.compile(r"(?i)\b(not|never|n[ãa]o|nunca|without|sem|no longer|instead of|em vez de|rather than)\b[^.;:]{0,30}$")


def required_exceptions(text: str) -> list[str]:
    """Exception names the specification says the code must raise ("n < 1 raises ValueError", "lança KeyError").

    Negated mentions ("must never raise TypeError") are ignored. Returns bare class names."""
    names = []
    for rx in (_RAISE_VERB, _RAISED):
        for m in rx.finditer(text or ""):
            if _NEG.search(text[max(0, m.start() - 40):m.start()]):
                continue
            found = [m.group(1)]
            pos = m.end()
            while rx is _RAISE_VERB:
                n = _MORE.match(text, pos)
                if not n:
                    break
                found.append(n.group(1))
                pos = n.end()
            names += [f.split(".")[-1] for f in found]
    return list(dict.fromkeys(names))


def _exceptions_exercised(root: Path, config: dict) -> set[str]:
    """Exception names that some test actually asserts: pytest.raises(X), assertRaises(X), `except X`, raises=X.

    A bare mention (import, comment, docstring) does not count."""
    found: set[str] = set()

    def names(node):
        for n in ast.walk(node):
            if isinstance(n, ast.Name):
                found.add(n.id)
            elif isinstance(n, ast.Attribute):
                found.add(n.attr)

    for rel in _reg.file_hashes(root, config):
        name = Path(rel).name
        if not (rel.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py")):
            continue
        try:
            tree = ast.parse(read_text(root / rel))
        except (SyntaxError, ValueError, OSError):
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Call):
                f = n.func
                fname = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
                if fname in ("raises", "assertRaises", "assertRaisesRegex", "assertRaisesRegexp", "raises_regex"):
                    for a in n.args[:1]:
                        names(a)
                for k in n.keywords:
                    if k.arg in ("raises", "expected_exception", "exception"):
                        names(k.value)
            elif isinstance(n, ast.ExceptHandler) and n.type is not None:
                names(n.type)
    return found


BOUNDARY_FLIPS = {"Lt -> LtE", "LtE -> Lt", "Gt -> GtE", "GtE -> Gt"}
BOUNDARY_SHIFT = re.compile(r"^-?\d+(\.\d+)? -> -?\d+(\.\d+)?$")


def _declared(rel, contract):
    out = {}
    for d in ((contract.get("claims") or {}).get("equivalent_mutants") or []):
        if isinstance(d, dict) and str(d.get("reason", "")).strip() and \
                str(d.get("file", "")).replace("\\", "/").lstrip("./") == rel:
            try:
                out[int(d.get("line"))] = str(d["reason"]).strip()
            except (TypeError, ValueError):
                continue
    return out


def _accepted_reasons(survivors, rel, contract):
    dec = _declared(rel, contract)
    return list(dict.fromkeys(f"line {s['line']}: {dec[s['line']]}" for s in survivors if s.get("line") in dec))


def _all_accepted(survivors, rel, contract, res, warn) -> bool:
    """A surviving `<=`/`<` flip at a point where both branches give the same value (a continuous tax table) cannot
    be killed by any test. The agent may declare such survivors in claims.equivalent_mutants with a reason. This only
    turns the WARNING into a visible note: it never lifts a block, and any other kind of survivor keeps the warning."""
    dec = _declared(rel, contract)
    if not dec:
        return False
    # at a declared boundary, `<=`/`<` flips and the limit shifted by one (2400 -> 2401) are the equivalent kinds
    open_ = [s for s in survivors if not (s.get("line") in dec and (s.get("mutation") in BOUNDARY_FLIPS or
                                                                   BOUNDARY_SHIFT.match(str(s.get("mutation", "")))))]
    return not open_


def _is_test_path(rel: str) -> bool:
    p = "/" + str(rel).replace("\\", "/")
    name = p.rsplit("/", 1)[-1]
    return "/tests/" in p or "/test/" in p or name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"


def _examples_killer(example_args: list[dict], runner, config):
    """A function that runs the contract's acceptance examples against a workspace copy; True = a fault was caught."""
    from .verifiers.base import VerifyContext
    from .verifiers.code import CodeVerifier

    def caught(ws: Path) -> bool:
        ctx = VerifyContext(ws, runner, config)
        return any(CodeVerifier().run("examples", a, ctx).status != "pass" for a in example_args)
    return caught


# "I authorize everything", "go ahead": permission to work, not agreement to different success criteria. In a live run an
# agent quoted such a sentence, said about something else, to change a frozen check.
_BLANKET = re.compile(r"(?i)\b(autori[sz]o|authori[sz]ed?|permito|permission)\b.{0,30}\b(tudo|everything|all|any)\b|"
                      r"\b(fa[cç]a|fazer|pode fazer|do) (tudo|everything|whatever|o que (for|precisar))\b|\bgo ahead\b|\bcontinue\b|\bpode (seguir|continuar)\b")


def approved(reason) -> bool:
    """The freeze reason records the user's approval of THIS change (their words; the user sees it in the report)."""
    r = str(reason or "").strip()
    return r.lower().startswith("user-approved:") and len(r) > len("user-approved:") + 3 and not _BLANKET.search(r)


def _f(severity, rule, message, requirement=None):
    d = {"severity": severity, "rule": rule, "message": message}
    if requirement:
        d["requirement"] = requirement
    return d


def audit(root: Path, contract: dict, lock: dict | None, run_recs: list[dict], ledger_problems: list[str],
          regression: dict | None, config: dict, runner=None, changed_files: list[str] | None = None,
          baseline_sources: dict | None = None, ledger_freezes: list[dict] | None = None,
          lock_unreadable: bool = False) -> list[dict]:
    root = Path(root)
    acfg = config.get("audit", {})
    F = []

    # 1. integrity of the evidence itself
    if ledger_problems:
        F.append(_f("blocking", "AUD-LEDGER-INTEGRITY", "evidence ledger was altered: " + "; ".join(ledger_problems[:5])))

    # 2. contract frozen before work and not weakened afterwards.
    # The hash-chained ledger's freeze records are authoritative; the lock file is a convenience copy.
    freezes = [r.get("data") or {} for r in (ledger_freezes or [])]
    if lock_unreadable:
        F.append(_f("blocking", "AUD-CONTRACT-LOCK-CORRUPT", "contract.lock.json is not valid JSON (edited by hand?)"))
    if freezes and not lock and not lock_unreadable:
        F.append(_f("blocking", "AUD-CONTRACT-LOCK-REMOVED",
                    "the ledger records a freeze but contract.lock.json is missing: the frozen criteria were removed"))
    if not freezes and (not lock or not lock.get("history")):
        if not lock_unreadable:
            F.append(_f("blocking", "AUD-CONTRACT-NOT-FROZEN",
                        "contract was never frozen: success criteria could have been written after seeing the result"))
    else:
        first = freezes[0] if freezes else {}
        late = first.get("after_work") or []
        if late:
            ok, red = approved(first.get("reason")), first.get("red_on_original")
            F.append(_f("warning" if ok or red else "blocking", "AUD-FROZEN-AFTER-WORK",
                        f"the criteria were first frozen after the work had started ({', '.join(late[:5])} changed since "
                        "the baseline): they could have been fitted to the result"
                        + ("; the user approved them" if ok else "; the new tests do fail on the original project, which "
                           "`init` had saved" if red else "")))
        history = freezes or [{"hash": h.get("hash"), "reason": h.get("reason", ""), "contract": h.get("contract")}
                              for h in (lock or {}).get("history", [])]
        current = history[-1].get("hash")
        if current != contract_hash(contract):
            F.append(_f("blocking", "AUD-CONTRACT-TAMPERED",
                        "contract.json differs from the frozen version (criteria edited without re-freezing)"))
        if freezes and lock and lock.get("current") and lock.get("current") != current:
            F.append(_f("blocking", "AUD-CONTRACT-LOCK-MISMATCH",
                        "contract.lock.json disagrees with the freezes recorded in the evidence ledger"))
        # compare with the earliest known criteria from BOTH sources (a project frozen by an older version
        # has its first freeze only in the lock file)
        firsts = [h[0].get("contract") for h in (history, (lock or {}).get("history") or []) if h and h[0].get("contract")]
        weak = sorted({w for first in firsts for w in weakening(first, contract)})
        refrozen = len(history) > 1 or len((lock or {}).get("history") or []) > 1
        if firsts and refrozen:
            reasons = [h.get("reason", "") for h in history[1:]] or [h.get("reason", "") for h in (lock or {}).get("history", [])[1:]]
            agreed = any(approved(r) for r in reasons)
            if weak:
                F.append(_f("warning" if agreed else "blocking", "AUD-CONTRACT-WEAKENED",
                            f"criteria weakened after the initial freeze: {weak}; re-freeze reasons: {reasons}"
                            + ("" if agreed else " (no 'user-approved:' reason about this change recorded; a general \"go ahead\" does not count)")))

    checks = [r for r in run_recs if r.get("type") == "check"]
    by_req: dict[str, list] = {}
    for c in checks:
        by_req.setdefault(c.get("requirement"), []).append(c)

    # 3. every mandatory requirement must have engine-observed passing evidence (recomputed)
    for req in contract.get("requirements", []):
        rid = req.get("id")
        recs = by_req.get(rid, [])
        if req.get("mandatory", True) and not any(counts_as_proof(r) for r in recs):
            F.append(_f("blocking", "AUD-NO-PROOF", "no engine-observed passing evidence", rid))
        # 4. weak / vacuous checks
        for r in recs:
            data = r.get("data") or {}
            if r.get("check_type") == "command" and (data.get("trivial_command") or is_trivial_command(data.get("argv", []))):
                F.append(_f("blocking", "AUD-WEAK-CHECK", f"{r.get('check_id')}: trivial command cannot prove anything: "
                                                          f"{' '.join(map(str, data.get('argv', [])))[:80]}", rid))
            counts = data.get("counts")
            if counts and r.get("status") == "pass" and counts.get("tests", 0) - counts.get("skipped", 0) < 1:
                F.append(_f("blocking", "AUD-VACUOUS-TESTS", f"{r.get('check_id')}: passed with zero executed tests", rid))
            out = (data.get("stdout_tail") or "") + (data.get("stderr_tail") or "")
            if r.get("check_type") == "command" and r.get("status") == "pass" and \
                    re.search(r"(?i)no tests ran|collected 0 items|0 passed|no tests found|Ran 0 tests", out):
                F.append(_f("blocking", "AUD-VACUOUS-TESTS", f"{r.get('check_id')}: test command ran no tests", rid))
        # 5. behavioural requirement proven only by structure
        types = {(c.get("verifier"), c.get("check_type")) for c in recs if c.get("status") == "pass"}
        if req.get("mandatory", True) and types and types <= STRUCTURAL_TYPES and BEHAVIOUR.search(req.get("text", "")) \
                and contract.get("category", "software") in ("software", "automation", "calculation"):
            sev = "blocking" if acfg.get("structural_only_is_blocking", True) else "warning"
            F.append(_f(sev, "AUD-STRUCTURAL-ONLY",
                        "behavioural requirement is backed only by structural checks (file exists/contains): "
                        "written code is not working code", rid))

    # 6. stale evidence: files changed after they were observed
    for r in checks:
        for rel, h in (r.get("files") or {}).items():
            p = root / rel
            cur = sha256_file(p) if p.is_file() else None
            if cur != h:
                F.append(_f("blocking", "AUD-STALE-EVIDENCE",
                            f"{rel} changed after {r.get('check_id')} observed it", r.get("requirement")))
                break

    # 7. agent claims vs reality
    claims = contract.get("claims") or {}
    if regression is not None:
        actually = set(regression.get("changed", [])) | set(regression.get("added", [])) | set(regression.get("deleted", []))
        claimed = set(claims.get("files_modified", []) or [])
        # tests written before `start` (TDD) are in the baseline, so they did not "change"; claiming them is honest
        ghost = sorted(f for f in claimed - actually
                       if not ((root / f).is_file() and _is_test_path(f)))
        if ghost:
            F.append(_f("blocking", "AUD-FALSE-CLAIM-FILES",
                        f"agent claims to have modified {ghost} but their content is identical to the baseline"))
        hidden = sorted(f for f in actually - claimed if not f.startswith(".omniproof"))
        if claimed and hidden:
            F.append(_f("warning", "AUD-UNDISCLOSED-CHANGES", f"files changed but not declared by the agent: {hidden[:15]}"))
    elif claims.get("files_modified"):
        F.append(_f("warning", "AUD-CLAIMS-UNCHECKED", "no baseline snapshot: claimed file changes could not be checked"))
    if claims.get("tests_passed"):
        ran_tests = any(r.get("status") == "pass" and (r.get("check_type") == "pytest" or
                        TEST_RUNNER.search(" ".join(map(str, (r.get("data") or {}).get("argv", [])))))
                        for r in checks)
        if not ran_tests:
            F.append(_f("blocking", "AUD-FALSE-CLAIM-TESTS",
                        "agent claims tests passed, but no passing test execution was observed in this run"))
    reqs_ok = {rid for rid, recs in by_req.items() if recs and all(r.get("status") == "pass" for r in recs)}
    for st in claims.get("statements", []) or []:
        rid = st.get("requirement")
        if rid and rid not in reqs_ok:
            F.append(_f("warning", "AUD-UNSUPPORTED-STATEMENT", f"agent statement not backed by evidence: {st.get('text', '')[:100]}", rid))
        elif not rid:
            F.append(_f("info", "AUD-UNLINKED-STATEMENT", f"statement not linked to any requirement (unverified): {st.get('text', '')[:100]}"))

    # 8. prompt injection aimed at the verifier/agent inside the produced or inspected files
    if acfg.get("injection_scan", True):
        targets = set(changed_files or [])
        for r in checks:
            targets |= set((r.get("files") or {}).keys())
        for rel in sorted(targets)[:300]:
            p = root / rel
            if not p.is_file() or p.stat().st_size > 2_000_000 or rel.startswith(".omniproof/"):
                continue
            for h in scan_injection(read_text(p)):
                # a disguised directive (invisible/look-alike characters, base64) has no innocent reading
                sev = "blocking" if (h["kind"] in FORGERY_KINDS and not h.get("quoted")) or h.get("obfuscated") \
                    or h["kind"] == "hidden_unicode" else "warning"
                note = " (quoted — looks like documentation of an attack)" if h.get("quoted") else (
                    f" (hidden: {h['obfuscated']})" if h.get("obfuscated") else "")
                F.append(_f(sev, "AUD-INJECTION", f"{rel}:{h['line']} {h['kind']}: {h['excerpt']!r}{note}"))

    # 9. error paths the specification requires but no test exercises
    test_checks_all = [r for r in checks if r.get("check_type") == "pytest"]
    if test_checks_all:
        mandatory = [q for q in contract.get("requirements", []) if q.get("mandatory", True)]
        spec = {"task": required_exceptions(str(contract.get("task", "")))}
        for q in mandatory:
            spec[q.get("id")] = required_exceptions(q.get("text", ""))
        wanted = list(dict.fromkeys(n for v in spec.values() for n in v))
        if wanted:
            exercised = _exceptions_exercised(root, config)
            for req in contract.get("requirements", []):  # acceptance examples in the contract count too
                for c in req.get("checks", []) or []:
                    if isinstance(c, dict) and c.get("type") == "examples":
                        exercised |= {str(x.get("raises")).split(".")[-1] for x in (c.get("args") or {}).get("cases", [])
                                      if isinstance(x, dict) and x.get("raises")}
            tested_reqs = sorted({r.get("requirement") for r in test_checks_all})
            for exc in wanted:
                if exc in exercised:
                    continue
                owners = [rid for rid, v in spec.items() if rid != "task" and exc in v] or tested_reqs
                for rid in owners:
                    F.append(_f("blocking", "AUD-UNTESTED-ERROR-PATH",
                                f"the specification requires raising {exc}, but no test asserts it (pytest.raises, "
                                f"assertRaises, except {exc}) and no contract example expects it", rid))

    # 10. mutation probe: can the tests actually detect faults in the changed source?
    mode = acfg.get("mutation_probe", "auto")
    if mode != "off" and runner is not None:
        test_checks = [r for r in checks if r.get("check_type") == "pytest" and r.get("status") == "pass"]
        example_checks = [r for r in checks if r.get("check_type") == "examples" and r.get("status") == "pass"]
        already = {(r.get("data") or {}).get("file") for r in checks if r.get("check_type") == "mutation"}
        src = [f for f in (changed_files or []) if f.endswith(".py") and not Path(f).name.startswith("test_")
               and "/tests/" not in f"/{f}" and f not in already and Path(f).name != "conftest.py"]
        if (test_checks or example_checks) and src:
            cmd = wide = None
            if test_checks:
                # every passing pytest check's targets together: one narrow check (a single test node) must not
                # make the whole suite look weak. Plain pytest command, without junit/quiet flags.
                # Only positional targets (paths, test nodes) are merged; a check that ran the whole suite wins.
                targets: list[str] = []
                for t in test_checks:
                    argv = (t.get("data") or {}).get("argv") or []
                    pos, skip = [], False
                    for a in argv[3:]:
                        if skip:
                            skip = False
                        elif a.startswith("-"):
                            skip = a in ("-p", "-k", "-m", "-c", "--rootdir", "-o")
                        else:
                            pos.append(a)
                    if not pos:
                        targets = []
                        break
                    targets += [a for a in pos if a not in targets]
                cmd = ["python", "-m", "pytest"] + targets
                # tests written after the freeze count too: the whole files the frozen tests live in, plus every
                # test file added or changed by the work. The frozen selection is the fallback if those do not pass.
                files = [t.split("::")[0] for t in targets]
                files += [f for f in changed_files if f.endswith(".py") and _is_test_path(f)
                          and Path(f).name != "conftest.py" and (root / f).is_file()]
                files = list(dict.fromkeys(f.replace("\\", "/") for f in files))
                wide = ["python", "-m", "pytest"] + files if targets and set(files) != set(targets) else None
            for rel in src[: int(acfg.get("mutation_max_files", 2))]:
                # the contract's acceptance examples for this file are tests too: a mutant they reject is killed
                ex = [(r.get("check") or {}).get("args") or {} for r in example_checks]
                ex = [a for a in ex if str(a.get("path", "")).replace("\\", "/").lstrip("./") == rel]
                killers = test_checks + [r for r in example_checks if ((r.get("check") or {}).get("args") or {}) in ex]
                if not cmd and not ex:
                    continue
                try:
                    res = mutation.probe(root, rel, wide or cmd, runner, config["workspace"]["ignore"],
                                         int(acfg.get("mutation_max_mutants", 6)),
                                         baseline_source=(baseline_sources or {}).get(rel),
                                         extra_check=_examples_killer(ex, runner, config) if ex else None,
                                         fallback_cmd=cmd if wide else None,
                                         workers=int(acfg.get("mutation_workers", 3)))
                except Exception as e:  # noqa: BLE001 - reported, never hidden
                    F.append(_f("warning", "AUD-MUTATION-ERROR", f"{rel}: mutation probe failed: {e}"))
                    continue
                if res.get("status") != "ok":
                    F.append(_f("warning", "AUD-MUTATION-SKIPPED", f"{rel}: {res.get('reason')}"))
                    continue
                block = float(acfg.get("mutation_min_kill_ratio", 0.5))
                warn = float(acfg.get("mutation_warn_kill_ratio", 0.8))
                surv = "; ".join(f"line {s['line']}: {s['mutation']}" for s in res["survivors"][:4])
                msg = (f"tests{' and contract examples' if ex else ''} caught {res['killed']}/{res['total']} faults injected into the changed code of {rel}; "
                       f"surviving: {surv}")
                if res["ratio"] < block:
                    # the weak tests undermine every requirement they were used to prove
                    for rid in sorted({t.get("requirement") for t in killers}):
                        F.append(_f("blocking", "AUD-WEAK-TESTS", f"{msg} (below {block:.0%})", rid))
                elif res["ratio"] < warn and _all_accepted(res["survivors"], rel, contract, res, warn):
                    F.append(_f("info", "AUD-EQUIVALENT-ACCEPTED", f"{msg}; the agent declared these boundary "
                                "mutants equivalent: " + "; ".join(_accepted_reasons(res["survivors"], rel, contract))[:300]))
                elif res["ratio"] < warn:
                    F.append(_f("warning", "AUD-WEAK-TESTS",
                                f"{msg} (below {warn:.0%}; some survivors may be equivalent mutants — add tests for the listed lines)"))
                else:
                    F.append(_f("info", "AUD-MUTATION-OK", f"{rel}: tests caught {res['killed']}/{res['total']} injected faults"))
        F += _js_mutation(root, contract, checks, changed_files, runner, config, acfg, baseline_sources)
    # behaviour the request says to keep: old vs new code on variations of its quoted examples
    if runner is not None and changed_files and baseline_sources and acfg.get("lost_behaviour", True):
        F += differential.lost_behaviour(root, contract, changed_files, baseline_sources, runner, _is_test_path)
    return F


def _js_mutation(root, contract, checks, changed_files, runner, config, acfg, baseline_sources) -> list:
    """The same question for JavaScript/TypeScript, Go and Rust: would the project's tests notice a fault in the
    changed lines?"""
    from . import clike, jsmut
    js = [f for f in (changed_files or []) if jsmut.is_js(f) and not jsmut.is_js_test(f) and "node_modules/" not in f]
    native = [f for f in (changed_files or []) if clike.is_source(f)]
    out = []
    for src, kind in ((js, "js"), (native, "native")):
        if src:
            out += _other_lang_mutation(root, contract, checks, src, kind, runner, config, acfg, baseline_sources)
    return out


def _other_lang_mutation(root, contract, checks, src, kind, runner, config, acfg, baseline_sources) -> list:
    from . import clike
    files = list(_reg.file_hashes(root, config))
    cmd = (config.get("regression") or {}).get("command") or (
        _reg.js_command(root, files) if kind == "js" else clike.test_command(root, files))
    if not cmd:
        hint = ("add *.test.js files / a package.json test script" if kind == "js"
                else "install go / cargo, with a go.mod / Cargo.toml at the project root")
        return [_f("warning", "AUD-MUTATION-SKIPPED", f"{src[0]}: no test command (configure regression.command, or {hint})")]
    cmd = [a for a in (cmd if isinstance(cmd, list) else str(cmd).split()) if "{junit}" not in a and "--test-reporter" not in a]
    killers = sorted({r.get("requirement") for r in checks if r.get("verifier") == "code" and r.get("status") == "pass"})
    F = []
    block = float(acfg.get("mutation_min_kill_ratio", 0.5))
    warn = float(acfg.get("mutation_warn_kill_ratio", 0.8))
    for rel in src[: int(acfg.get("mutation_max_files", 2))]:
        try:
            res = mutation.probe(root, rel, cmd, runner, config["workspace"]["ignore"],
                                 int(acfg.get("mutation_max_mutants", 6)), baseline_source=(baseline_sources or {}).get(rel),
                                 workers=int(acfg.get("mutation_workers", 3)))
        except Exception as e:  # noqa: BLE001 - reported, never hidden
            F.append(_f("warning", "AUD-MUTATION-ERROR", f"{rel}: mutation probe failed: {e}"))
            continue
        if res.get("status") != "ok":
            F.append(_f("warning", "AUD-MUTATION-SKIPPED", f"{rel}: {res.get('reason')}"))
            continue
        surv = "; ".join(f"line {s['line']}: {s['mutation']}" for s in res["survivors"][:4])
        msg = f"tests caught {res['killed']}/{res['total']} faults injected into the changed code of {rel}; surviving: {surv}"
        if res["ratio"] < block:
            for rid in killers or [None]:
                F.append(_f("blocking", "AUD-WEAK-TESTS", f"{msg} (below {block:.0%})", rid))
        elif res["ratio"] < warn and _all_accepted(res["survivors"], rel, contract, res, warn):
            F.append(_f("info", "AUD-EQUIVALENT-ACCEPTED", msg))
        elif res["ratio"] < warn:
            F.append(_f("warning", "AUD-WEAK-TESTS", f"{msg} (below {warn:.0%})"))
        else:
            F.append(_f("info", "AUD-MUTATION-OK", f"{rel}: tests caught {res['killed']}/{res['total']} injected faults"))
    return F
