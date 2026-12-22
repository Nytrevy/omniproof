"""Orchestration: baseline -> freeze -> run (verify + regression + audit) -> report -> check-report."""
from __future__ import annotations

import re
import shutil
import tempfile

import platform
import sys
import time
from fnmatch import fnmatch
from pathlib import Path

from . import __version__
from . import auditor, binding, contract as C, original, quality, regression, report, standards
from .config import load_config
from .evidence import INFERRED, OBSERVED, Ledger
from .requirements import analyze
from .security import PolicyError, SafeRunner, redact
from .util import canonical, read_json, sha256_text, write_json
from .verifiers import check_type_map, registry
from .verifiers.base import ERROR, ArgError, VerifyContext
from .util import write_text as _wt


class ContractError(Exception):
    pass


class BudgetExceeded(Exception):
    pass


def _redact_data(obj):
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, dict):
        return {k: _redact_data(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_data(v) for v in obj]
    return obj


def _config_hash(config: dict) -> str:
    return sha256_text(canonical({k: config.get(k) for k in ("regression", "limits", "security")}))


def tests_note(t, config) -> str:
    """What the baseline knows about the test suite, in words (never "not configured" when it ran)."""
    if t is None:
        return "no test command found (set regression.command)"
    if t.get("counts"):
        return ""
    if t.get("timed_out"):
        return (f"the test suite timed out after {t.get('duration_s', 0):.0f}s, so per-test results are missing: raise "
                "regression.timeout_s in .omniproof/config.json and run `start` again")
    return t.get("junit_error") or t.get("junit_note") or f"ran (exit {t.get('exit_code')}), no per-test results"


PRESERVE_RX = re.compile(
    r"(?i)\b(continua\w*|mant[eé]m|manter|mantenha|preserv\w*|still|keeps?|kept|unchanged|existing|existentes?|"
    r"como hoje|as before|n[aã]o (deve |pode |vai )?(muda|quebr|alter)\w*|continue\w*|"
    r"(must|should) not (change|break)|do(es)? not change|without changing|sem (mudar|alterar|quebrar))\b")


CODE_RX = re.compile(r"(?i)\.(py|pyx|js|mjs|cjs|jsx|ts|tsx|go|rs|java|kt|c|h|cc|cpp|hpp|cs|rb|php|swift|scala|sql|sh|ps1)$")


def _cases_of(cases: dict, node: str) -> dict:
    """The JUnit cases ("tests.test_x.TestA::test_b[1]": "passed") of one pytest node id."""
    rel, *names = node.replace("\\", "/").split("::")
    key = ".".join([re.sub(r"\.py$", "", rel).replace("/", "."), *names[:-1]]) + "::" + (names[-1] if names else "")
    return {k: v for k, v in cases.items() if k == key or k.startswith(key + "[")}


def _case_status(cases: dict, node: str) -> str | None:
    """"passed" if every case of the node id passed, "failed" if one did not, None if there is none."""
    got = list(_cases_of(cases, node).values())
    return None if not got else "passed" if all(v == "passed" for v in got) else "failed"


def _is_test_file(rel: str) -> bool:
    p = "/" + rel.replace("\\", "/")
    name = p.rsplit("/", 1)[-1]
    return ("/tests/" in p or "/test/" in p or name.startswith("test_") or name.endswith(("_test.py", ".test.js",
            ".spec.js", ".test.ts", ".spec.ts", "_test.go")) or name == "conftest.py")


class Workspace:
    def __init__(self, root, config_path: Path | None = None):
        self.root = Path(root).resolve()
        self.dir = self.root / ".omniproof"
        self.config = load_config(self.root, config_path)
        self.contract_path = self.dir / "contract.json"
        self.lock_path = self.dir / "contract.lock.json"
        self.baseline_path = self.dir / "baseline.json"
        self.plan_path = self.dir / "plan.json"
        self.plan_state_path = self.dir / "plan_state.json"
        self.report_json = self.dir / "report.json"
        self.report_md = self.dir / "report.md"
        self.ledger = Ledger(self.dir / "ledger.jsonl")
        self.runner = SafeRunner(self.root, self.config)
        self.registry = registry(self.config, self.root)
        self._lock_unreadable = False

    # ------------------------------------------------------------------ setup
    def init(self, task: str, force: bool = False) -> dict:
        a = analyze(task)
        self._locate_functions(a)
        if self.contract_path.exists() and not force:
            raise ContractError(f"{self.contract_path} already exists (use --force to overwrite the draft)")
        write_json(self.contract_path, a["contract_draft"])
        write_json(self.dir / "analysis.json", a)
        # keep the project as it is now; `init` again for the same request must not replace it with the changed code
        tid = original.task_id(task)
        if self._original().ok and self._original_record().get("task") == tid:
            return a
        saved = original.save(self.root, self.config, self.dir)
        if saved:
            self.ledger.append({"type": "original", "kind": OBSERVED, "source": "engine", "run": None,
                                "data": {**saved, "task": tid}})
        gi = self.dir / ".gitignore"
        if not gi.exists():
            _wt(gi, "# OMNIPROOF working files; commit report.md if you want to keep the proof\n*\n!report.md\n")
        return a

    def _locate_functions(self, a: dict) -> None:
        """"Which .py file defines plural?" is a question for the project, not for the user. The drafted example stays a
        suggestion: "plural(x) returns y" in a bug report is often the wrong value, so it never becomes a check by itself."""
        qs = {q.get("requirement"): q for q in a["ambiguities"] if str(q.get("question", "")).startswith("Which .py file defines ")}
        if not qs:
            return
        srcs = [f for f in regression.file_hashes(self.root, self.config) if f.endswith(".py") and not _is_test_file(f)][:3000]
        text = {}
        for rel in srcs:
            try:
                text[rel] = (self.root / rel).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
        for rid, q in qs.items():
            found = True
            for c in next((r["suggested_checks"] for r in a["requirements"] if r["id"] == rid), []):
                args = c.get("args") or {}
                if args.get("path") != "<module.py>":
                    continue
                name = re.escape(str(args.get("function", "")).split(".")[-1])
                where = [rel for rel, t in text.items() if re.search(rf"(?m)^[ \t]*(?:async )?def {name}\(", t)]
                found = found and bool(where)
                if len(where) == 1:
                    args["path"] = where[0]
            if found:
                a["ambiguities"].remove(q)

    def _original_record(self) -> dict:
        recs = [r for r in self.ledger.records() if r.get("type") == "original"]
        return (recs[-1].get("data") or {}) if recs and not self.ledger.verify_chain() else {}

    def _original(self) -> original.Original:
        return original.Original(self.dir / original.NAME, self._original_record().get("sha256"))

    def _weakened_before_start(self, orig) -> list[str]:
        if not orig.ok:
            return []
        return orig.weakened_tests(self.root, (read_json(self.contract_path) or {}).get("allowed_test_edits") or [])

    def _new_tests(self, orig) -> list[str]:
        """Test files written since `init`, when some older ones exist too (else there is no suite to protect)."""
        if not orig.ok or not any(regression.test_like(f) for f in orig.names):
            return []
        return [f for f in regression.file_hashes(self.root, self.config) if regression.test_like(f) and f not in orig.names]

    def _before_the_work(self, orig):
        """Baseline and red run on the project saved by `init`, with today's tests: `start` came after the work."""
        tmp = Path(tempfile.mkdtemp(prefix="omniproof-orig-"))
        try:
            left = orig.rebuild(self.root, self.config, tmp, _is_test_file)
            (tmp / ".omniproof").mkdir(exist_ok=True)
            shutil.copy2(self.contract_path, tmp / ".omniproof" / "contract.json")
            w = Workspace(tmp)
            w.config, w.registry = self.config, self.registry
            w.runner = SafeRunner(tmp, self.config)
            w.runner.stands_for = self.root
            b = w.baseline(self._new_tests(orig))
            pending = w._red_results(C.load(self.contract_path), just_ran=True)
            shutil.copy2(w.baseline_path, self.baseline_path)
            return b, pending, sorted(set(orig.changed(self.root)) | set(left))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def validate(self) -> dict:
        contract = C.load(self.contract_path)
        return C.validate(contract, set(self.registry), check_type_map(self.registry))

    def baseline(self, new_tests: list | None = None) -> dict:
        """`new_tests`: files written for this task. The project's suite runs without them: a new test that hangs or eats
        the memory on the old code (that is the bug) must not take the results of the existing tests with it."""
        old = read_json(self.baseline_path) if self.baseline_path.exists() else None
        new = set(new_tests or [])
        rest = lambda files: {f: h for f, h in files.items() if f not in new}
        same = (isinstance(old, dict) and (old.get("tests") or {}).get("counts")
                and old.get("fingerprint") == regression.fingerprint(regression.file_hashes(self.root, self.config))
                and old.get("config_hash") == _config_hash(self.config))
        if same:  # `start` again with no file changed: the suite's result cannot have changed, don't rerun it
            snap = old
        elif (new and isinstance(old, dict) and (old.get("tests") or {}).get("without") and (old.get("tests") or {}).get("counts")
              and old.get("config_hash") == _config_hash(self.config)
              and rest({f: h for f, h in (old.get("files") or {}).items() if f not in old["tests"]["without"]})
              == rest(regression.file_hashes(self.root, self.config))):
            # a refused `start` and then only new tests changed: the suite, which runs without them, has the same result
            snap = regression.snapshot(self.root, self.config, self.runner, with_tests=False)
            snap["config_hash"], snap["tests"] = _config_hash(self.config), {**old["tests"], "without": sorted(new)}
            snap["tests"].pop("new_cases", None)
            write_json(self.baseline_path, snap)
        else:
            snap = regression.snapshot(self.root, self.config, self.runner, without=sorted(new))
            if new and snap["tests"]:
                snap["tests"]["without"] = sorted(new)
            snap["config_hash"] = _config_hash(self.config)
            write_json(self.baseline_path, snap)
        t = snap["tests"]
        return {"files": len(snap["files"]), "fingerprint": snap["fingerprint"],
                "without": len((t or {}).get("without") or []), "tests": (t or {}).get("counts"), "test_exit": (t or {}).get("exit_code"),
                "tests_note": tests_note(t, self.config)}

    def review(self) -> dict:
        """Weak acceptance criteria, found before the work instead of after it."""
        contract = C.load(self.contract_path)
        v = C.validate(contract, set(self.registry), check_type_map(self.registry))
        try:
            analysis = read_json(self.dir / "analysis.json")
        except ValueError:
            analysis = None
        res = quality.summary(quality.review(contract, analysis, self._case_letters()))
        res["errors"] = v["errors"]
        res["ok"] = res["ok"] and not v["errors"]
        return res

    @staticmethod
    def _pytest_targets(req: dict) -> list[str]:
        return [str(a) for c in req.get("checks") or [] if c.get("bound_by") for a in (c.get("args") or {}).get("args") or []]

    def _case_letters(self) -> dict:
        return binding.letters(binding.find(self.root, regression.file_hashes(self.root, self.config)))

    def freeze(self, reason: str = "", accept_weak: str = "", _red_on_original: bool = False) -> dict:
        v = self.validate()
        if v["errors"]:
            raise ContractError("contract invalid: " + "; ".join(v["errors"]))
        rv = self.review()
        blocking = [f for f in rv["findings"] if f["severity"] == "blocking"]
        if blocking and not accept_weak.strip():
            raise ContractError("contract too weak to prove anything: " + "; ".join(
                f"{f.get('requirement', '-')} {f['rule']}: {f['message']}" for f in blocking)
                + ". Fix the checks, or freeze with --accept-weak \"<what the user agreed to>\"")
        after_work = []
        if not any(r.get("type") == "freeze" for r in self.ledger.records()) and not (self._read_lock() or {}).get("history"):
            base = read_json(self.baseline_path)
            if base:  # first freeze: was the work already done? (tests written first are fine: that is TDD)
                now, before = regression.file_hashes(self.root, self.config), base.get("files") or {}
                after_work = sorted(f for f in set(now) | set(before)
                                    if now.get(f) != before.get(f) and not _is_test_file(f))
        e = C.freeze(self.contract_path, self.lock_path, reason)
        # the freeze is also written to the hash-chained ledger: deleting or rewriting contract.lock.json
        # can no longer erase the original criteria
        self.ledger.append({"type": "freeze", "kind": OBSERVED, "source": "engine", "run": None,
                            "data": {"hash": e["hash"], "reason": e["reason"], "contract": e["contract"],
                                     "after_work": after_work[:20], "red_on_original": _red_on_original,
                                     "review": rv["findings"], "accepted_weak": accept_weak.strip() if blocking else ""}})
        return {"hash": e["hash"], "reason": e["reason"], "warnings": v["warnings"], "review": rv["findings"]}

    # ------------------------------------------------------------------ run
    def run(self) -> dict:
        t0 = time.perf_counter()
        contract = C.load(self.contract_path)
        v = C.validate(contract, set(self.registry), check_type_map(self.registry))
        if v["errors"]:
            raise ContractError("contract invalid: " + "; ".join(v["errors"]))
        runs = self.ledger.runs()
        limit = int(self.config["limits"]["max_verify_runs"])
        if len(runs) >= limit:
            raise BudgetExceeded(f"verification budget exhausted ({len(runs)}/{limit} runs). Stop fixing and report "
                                 f"the current state to the user; they can raise limits.max_verify_runs.")
        run_id = f"run-{len(runs) + 1:03d}"
        pre = regression.file_hashes(self.root, self.config)
        pre_fp = regression.fingerprint(pre)
        L = self.ledger
        lock = self._read_lock()
        L.append({"type": "run_start", "kind": OBSERVED, "source": "engine", "run": run_id,
                  "data": {"contract_hash": C.contract_hash(contract), "fingerprint": pre_fp, "contract": contract,
                           "plan_state": read_json(self.plan_state_path), "warnings": v["warnings"],
                           "config_source": self.config.get("_source", "defaults"),
                           "lock_current": (lock or {}).get("current"),
                           "max_verify_runs": limit,
                           "environment": {"omniproof": __version__, "python": platform.python_version(),
                                           "platform": sys.platform}}})
        # cheap checks first. The project's suite can take minutes: when a mandatory check already failed the verdict
        # cannot be VERIFIED, so the suite waits for the next run. When it does run, it runs once: `code.suite` reads
        # that result instead of running it again.
        base = read_json(self.baseline_path)
        bt = (base or {}).get("tests") or {}
        ctx = VerifyContext(self.root, self.runner, self.config, baseline_cases=bt.get("cases"),
                            baseline_tests=bt or None, regression={"findings": []})
        todo = list(self._checks(contract))
        is_suite = lambda chk: (chk.get("verifier"), chk.get("type")) == ("code", "suite")
        shared = self._one_pytest_run(todo, ctx)
        done = {cid: shared.get(cid) or self._execute(chk, ctx) for _, cid, chk in todo if not is_suite(chk)}
        failed = [cid for req, cid, chk in todo if req.get("mandatory", True) and cid in done
                  and done[cid]["status"] != "pass"]
        cmp, changed = None, []
        if base:
            want = base.get("tests") is not None
            skip = want and bool(failed) and bool(self.config["regression"].get("fail_fast", True))
            cur = regression.snapshot(self.root, self.config, self.runner, with_tests=want and not skip, base=base)
            cmp = regression.compare(base, cur, self.config, contract.get("allowed_test_edits"), tests_skipped=skip)
            for f in cmp["findings"]:
                if f["rule"] == "REG-AUTHORIZED-TEST-EDITS":
                    f["message"] += f" ({contract.get('allowed_test_edits_reason') or 'the contract gives no approval of the user'})"
            if skip:
                cmp["suite_skipped"] = failed[:10]
            changed = cmp["changed"] + cmp["added"]
        ctx.regression = cmp or {"findings": []}
        for req, cid, chk in todo:
            rec = done.get(cid) or self._execute(chk, ctx)
            kind = OBSERVED if rec.pop("evidence_kind", OBSERVED) == OBSERVED else INFERRED
            L.append({"type": "check", "kind": kind, "source": f"verifier:{rec.pop('verifier_name')}", "run": run_id,
                      "requirement": req["id"], "check_id": cid, **rec})
        if base:
            L.append({"type": "regression", "kind": OBSERVED, "source": "regression", "run": run_id, "data": cmp})
        else:
            L.append({"type": "regression", "kind": OBSERVED, "source": "regression", "run": run_id,
                      "data": {"findings": [{"severity": "info", "rule": "REG-NO-BASELINE",
                                             "message": "no baseline snapshot was taken before the work: regressions and "
                                                        "claimed file changes were not checked"}]}})
        run_recs = L.run_records(run_id)
        freezes = [r for r in L.records() if r.get("type") == "freeze"]
        findings = auditor.audit(self.root, contract, lock, run_recs, L.verify_chain(), cmp,
                                 self.config, self.runner, changed, (base or {}).get("sources"), freezes,
                                 lock_unreadable=self._lock_unreadable)
        findings += self._focus_findings(contract, findings + ((cmp or {}).get("findings") or []), cmp, runs)
        post_fp = regression.fingerprint(regression.file_hashes(self.root, self.config))
        if post_fp != pre_fp:
            findings.append({"severity": "warning", "rule": "AUD-WORKSPACE-MUTATED",
                             "message": "workspace files changed while verification was running (tests writing files?)"})
        if not runs and self.report_json.exists() and (read_json(self.report_json) or {}).get("run", "run-001") != "run-001":
            findings.append({"severity": "warning", "rule": "AUD-LEDGER-RESET",
                             "message": "a report from a later run exists but the ledger has no earlier runs (ledger reset?)"})
        L.append({"type": "audit", "kind": OBSERVED, "source": "auditor", "run": run_id, "data": {"findings": findings}})
        L.append({"type": "run_end", "kind": OBSERVED, "source": "engine", "run": run_id,
                  "data": {"duration_s": round(time.perf_counter() - t0, 3), "commands": self.runner.invocations}})
        rep = self.build_report(run_id)
        write_json(self.report_json, rep)
        _wt(self.report_md, report.to_markdown(rep))
        return rep

    def _focus_findings(self, contract: dict, current: list[dict], cmp: dict | None, runs: list[str]) -> list[dict]:
        """Is the work aimed at the frozen target? Red-first, scope and progress between runs."""
        F = []
        recs = self.ledger.records()
        h = C.contract_hash(contract)
        red: dict[str, dict] = {}
        for r in recs:  # the latest red run for THIS contract
            if r.get("type") == "red" and r.get("contract_hash") == h:
                red.setdefault(r["requirement"], {})[r["check_id"]] = r.get("status")
        for req in contract["requirements"]:
            got = red.get(req["id"])
            if got and req.get("mandatory", True) and not req.get("preserve") and all(s == "pass" for s in got.values()):
                F.append({"severity": "warning", "rule": "AUD-NOT-RED-FIRST", "requirement": req["id"],
                          "message": "its checks already passed before the work (red-first run): they cannot show "
                                     "that the work was done"})
        paths = (contract.get("scope") or {}).get("paths")
        if paths and cmp is not None:
            touched = cmp.get("changed", []) + cmp.get("added", []) + cmp.get("deleted", [])
            out = sorted(f for f in touched if not f.startswith(".omniproof") and not any(fnmatch(f, p) for p in paths))
            if out:
                F.append({"severity": "warning", "rule": "AUD-OUT-OF-SCOPE",
                          "message": f"files changed outside the agreed scope {paths}: {out[:10]}. Undo them or ask the "
                                     "user; new ideas are follow-ups, not part of this task"})
        F += self._reference_findings(contract, cmp)
        # a named case (cases.py) that disappeared from the contract, or that only the agent's word covers
        try:
            drafted = [c for r in (read_json(self.dir / "analysis.json") or {}).get("requirements", []) for c in r.get("cases") or []]
        except (ValueError, AttributeError, TypeError):
            drafted = []
        kept = {c for r in contract["requirements"] for c in r.get("cases") or []}
        gone = [c for c in drafted if c not in kept]
        said = [f"{r['id']}{k}: {v}" for r in contract["requirements"] for k, v in (r.get("cases_covered") or {}).items()]
        if gone:
            F.append({"severity": "warning", "rule": "AUD-CASE-DROPPED",
                      "message": f"named in the request, removed from the contract by the agent: {gone[:8]}"})
        if said:
            F.append({"severity": "warning", "rule": "AUD-CASE-CLAIMED", "message": "covered only by the agent's word: " + "; ".join(said)[:400]})
        key = lambda fs: sorted({(f["rule"], f.get("requirement") or "") for f in fs if f.get("severity") == "blocking"})
        now = key(current)
        if runs and now:
            prev_run = runs[-1]
            prev = [f for r in recs if r.get("run") == prev_run and r.get("type") in ("audit", "regression")
                    for f in (r.get("data") or {}).get("findings", [])]
            if key(prev) == now:
                F.append({"severity": "warning", "rule": "AUD-NO-PROGRESS",
                          "message": f"the same blocking findings as {prev_run}: the last change did not move the work "
                                     "forward. Stop and report the state to the user instead of trying again"})
        return F

    @staticmethod
    def _checks(contract: dict):
        for req in contract["requirements"]:
            for j, chk in enumerate(req.get("checks", []), 1):
                if chk.get("verifier") != "none":
                    yield req, f"{req['id']}.c{j}", chk

    def _execute(self, chk: dict, ctx) -> dict:
        ver = self.registry[chk["verifier"]]
        spec = _redact_data({"verifier": chk.get("verifier"), "type": chk.get("type"), "args": chk.get("args", {})})
        try:
            res = ver.run(chk.get("type", ""), chk.get("args", {}), ctx)
            status, summary, data, files = res.status, res.summary, res.data, res.files
        except ArgError as e:
            status, summary, data, files = ERROR, f"bad arguments: {e}", {}, {}
        except PolicyError as e:
            status, summary, data, files = ERROR, f"refused by security policy: {e}", {"policy": True}, {}
        except Exception as e:  # noqa: BLE001 - every crash is evidence, never hidden
            status, summary, data, files = ERROR, f"verifier crashed: {type(e).__name__}: {e}", {}, {}
        return {"verifier_name": ver.name, "evidence_kind": getattr(ver, "evidence_kind", OBSERVED), "verifier": ver.name, "check_type": chk.get("type"), "check": spec,
                "check_hash": sha256_text(canonical(spec)), "status": status, "summary": redact(summary),
                "data": _redact_data(data), "files": files}

    def _from_cases(self, chk: dict, cases: dict, data: dict) -> dict | None:
        """The result of a test check whose tests have just run together with others, or None: then it runs on its own."""
        nodes = [str(a) for a in chk["args"]["args"]]
        per = [_cases_of(cases, n) for n in nodes]
        if not all(per) or any(v not in ("passed", "failed", "error") for p in per for v in p.values()):
            return None
        mine = {k: v for p in per for k, v in p.items()}
        bad = [k for k, v in mine.items() if v != "passed"]
        n = {v: list(mine.values()).count(v) for v in ("passed", "failed", "error")}
        spec = _redact_data({"verifier": "code", "type": "pytest", "args": chk["args"]})
        return {"verifier_name": "code", "evidence_kind": OBSERVED, "verifier": "code", "check_type": "pytest", "check": spec,
                "check_hash": sha256_text(canonical(spec)), "status": "fail" if bad else "pass", "files": {},
                "summary": redact(f"{n['failed']} failed, {n['error']} errors: {bad[:10]}" if bad
                                  else f"{len(mine)} tests executed, all passed"),
                "data": _redact_data({"argv": ["python", "-m", "pytest", *nodes, "-q"], "test_runner": "pytest", "timed_out": False,
                                      "counts": {"tests": len(mine), "skipped": 0, **n}, "cases": mine, **data})}

    @staticmethod
    def _bound(chk: dict) -> bool:
        return bool(chk.get("bound_by")) and (chk.get("verifier"), chk.get("type")) == ("code", "pytest") \
            and set(chk.get("args") or {}) == {"args"}

    def _one_pytest_run(self, todo: list, ctx) -> dict:
        """Tests bound by name run in ONE pytest process instead of one per requirement: starting pytest and importing the
        project is most of the time. Anything but a clean, complete result and each check runs alone, as before."""
        mine = [(cid, chk) for _req, cid, chk in todo if self._bound(chk)]
        if len(mine) < 2:
            return {}
        nodes = list(dict.fromkeys(str(a) for _cid, chk in mine for a in chk["args"]["args"]))
        d = self._execute({"verifier": "code", "type": "pytest", "args": {"args": nodes}}, ctx)["data"]
        if not d.get("cases") or d.get("timed_out"):
            return {}
        got = {cid: self._from_cases(chk, d["cases"], {"exit_code": d.get("exit_code"), "ran_with": len(nodes),
                                                       "stdout_tail": d.get("stdout_tail", "")}) for cid, chk in mine}
        return {cid: r for cid, r in got.items() if r}

    # ------------------------------------------------------------------ red first (TDD)
    def red(self, _pending: list | None = None) -> dict:
        """Run the frozen checks BEFORE the work. A check that already passes cannot show the work was done."""
        contract = C.load(self.contract_path)
        lock = self._read_lock()
        h = C.contract_hash(contract)
        if not lock or lock.get("current") != h:
            raise ContractError("freeze the contract first (`omniproof freeze`): red-first runs the frozen checks")
        if _pending is None:
            self._check_untouched()
            _pending = self._red_results(contract)
        out: dict[str, list] = {}
        for req, cid, rec in _pending:
            self.ledger.append({"type": "red", "kind": OBSERVED, "source": "red-first", "run": None,
                                "contract_hash": h, "requirement": req["id"], "check_id": cid, **rec})
            out.setdefault(req["id"], []).append({"check_id": cid, "status": rec["status"], "summary": rec["summary"][:160]})
        already = [rid for rid, cs in out.items() if all(c["status"] == "pass" for c in cs)
                   and not next(r for r in contract["requirements"] if r["id"] == rid).get("preserve")]
        return {"requirements": out, "already_passing": already,
                "note": ("these checks pass before any work, so they cannot show the work was done: make them stricter, "
                         "or mark the requirement \"preserve\": true if it is about keeping existing behaviour, then "
                         "re-freeze") if already else "every requirement's checks fail before the work: good"}

    def _check_untouched(self):
        base = read_json(self.baseline_path)
        if base:
            now, before = regression.file_hashes(self.root, self.config), base.get("files") or {}
            changed = sorted(f for f in set(now) | set(before) if now.get(f) != before.get(f))
            # new or edited TESTS are allowed: writing the tests first is the point of TDD. Any other change means
            # the work has started, and a red run would prove nothing.
            work = [f for f in changed if not _is_test_file(f)]
            if work:
                raise ContractError("files changed since the baseline: the work has started, so a red run would prove "
                                    f"nothing ({', '.join(work[:5])}). Run it after `freeze` and before changing any "
                                    "file except tests")

    def _red_results(self, contract, just_ran: bool = False) -> list:
        """`just_ran`: the baseline was taken a moment ago with these same tests in place, so their results are known."""
        bt = (read_json(self.baseline_path) or {}).get("tests") or None
        ctx = VerifyContext(self.root, self.runner, self.config, baseline_cases=(bt or {}).get("cases"),
                            baseline_tests=bt)
        res = []
        todo = list(self._checks(contract))
        known = {cid: self._from_cases(chk, ctx.baseline_cases, {"exit_code": None, "seen_in": "baseline run"})
                 for _req, cid, chk in todo if self._bound(chk)} if just_ran and ctx.baseline_cases else {}
        if not all(known.values()) or not known:
            known = {**self._one_pytest_run([t for t in todo if not known.get(t[1])], ctx), **{k: v for k, v in known.items() if v}}
        for req, cid, chk in todo:
            rec = known.get(cid) or self._execute(chk, ctx)
            rec.pop("verifier_name")
            rec.pop("files")
            rec.pop("evidence_kind", None)
            res.append((req, cid, rec))
        return res

    def _reference_findings(self, contract: dict, cmp: dict | None) -> list[dict]:
        """A requirement that promises a whole external standard needs a reference the agent did not write."""
        known = list(((read_json(self.baseline_path) or {}).get("files") or {})) if self.baseline_path.exists() else []
        touched = [f for k in ("changed", "deleted") for f in (cmp or {}).get(k, [])]
        out = []
        for req in contract["requirements"]:
            if not req.get("mandatory", True):
                continue
            src = []
            for c in req.get("checks") or []:
                for a in (c.get("args") or {}).get("args") or []:
                    p = self.root / str(a).split("::")[0]
                    for f in ([p] if p.is_file() else sorted(p.rglob("*.py"))[:50] if p.is_dir() else []):
                        src.append(f.read_text(encoding="utf-8", errors="replace"))
            why = standards.problem(req, str(contract.get("task", "")), known, touched, "\n".join(src))
            if why:
                out.append({"severity": "blocking", "rule": "AUD-NO-REFERENCE", "requirement": req["id"], "message": why})
        return out

    def _bind_tests(self):
        """Tests named test_r<N>_* become the checks of requirement R<N> (only where it has none yet)."""
        if self.lock_path.exists():
            return [], []
        raw = read_json(self.contract_path)
        if not isinstance(raw, dict):
            return [], []
        tagged = binding.find(self.root, regression.file_hashes(self.root, self.config))
        bound = binding.bind(raw, tagged)
        if bound:
            write_json(self.contract_path, raw)
        return bound, binding.unknown_tags(raw, tagged)

    def start(self, accept_weak: str = "") -> dict:
        """review + baseline + red + freeze in one call. The checks run BEFORE the freeze, so a check that cannot run
        (bad arguments, refused command) is fixed for free instead of needing the user's approval to change later."""
        bound, stray = self._bind_tests()
        rv = self.review()
        rv["bound"], rv["stray_tags"] = bound, stray
        if not rv["ok"] and not accept_weak:
            return {"started": False, "review": rv, "broken": []}
        orig = self._original()
        raw0 = read_json(self.contract_path) or {}
        if raw0.get("allowed_test_edits") and not C.user_approved(raw0.get("allowed_test_edits_reason")):
            return {"started": False, "review": rv, "broken": [], "not_allowed": list(raw0["allowed_test_edits"])}
        weakened = self._weakened_before_start(orig)
        if weakened:
            return {"started": False, "review": rv, "broken": [], "weakened": weakened}
        contract = C.load(self.contract_path)
        late = orig.ok and any(CODE_RX.search(f) and not _is_test_file(f) for f in orig.changed(self.root))
        if late:
            b, pending, _ = self._before_the_work(orig)
        else:
            b = self.baseline(self._new_tests(orig))
            pending = self._red_results(contract, just_ran=True)
            if orig.ok and self._proves_nothing(contract, pending) and any(
                    f not in orig.names and CODE_RX.search(f) and not _is_test_file(f)
                    for f in regression.file_hashes(self.root, self.config)):
                late = True  # the work was a new file
                b, pending, _ = self._before_the_work(orig)
        rv["late"] = late
        broken = [{"requirement": req["id"], "check_id": cid, "summary": rec["summary"][:200]} for req, cid, rec in pending
                  if rec["status"] == ERROR and (rec["summary"].startswith(("bad arguments", "refused by security policy")))]
        if broken:
            return {"started": False, "review": rv, "baseline": b, "broken": broken}
        # requirements whose checks already pass: "keeps working" ones are preserve by nature; any other one would
        # prove nothing, and is reported BEFORE the freeze, when fixing it costs nothing
        raw = read_json(self.contract_path)
        green = self._proves_nothing(raw, pending, preserve_words=False)
        early = self._proves_nothing(raw, pending)
        auto = [rid for rid in green if rid not in early]
        for r in raw.get("requirements", []):
            if r.get("id") in auto:
                r["preserve"] = True
        if early and not accept_weak:
            return {"started": False, "review": rv, "baseline": b, "broken": [], "already_passing": early}
        if auto:
            write_json(self.contract_path, raw)
            contract = C.load(self.contract_path)
            pending = [(next(r for r in contract["requirements"] if r["id"] == req["id"]), cid, rec)
                       for req, cid, rec in pending]
        rv["auto_preserve"] = auto
        # a new test that passes before the work while its siblings fail: that case is not broken, or the test is too
        # weak to see it (an input too small to be slow, a value the old code already gives)
        snap = read_json(self.baseline_path) or {}
        before = (snap.get("tests") or {}).get("cases") or {}
        if (snap.get("tests") or {}).get("without"):
            fresh = {k: v for _r, _c, rec in pending for k, v in ((rec.get("data") or {}).get("cases") or {}).items() if k not in before}
            snap["tests"]["new_cases"] = fresh  # how the new tests did before the work
            write_json(self.baseline_path, snap)
            before = {**before, **fresh}
        rv["green_before"] = sorted({t for r in contract["requirements"] if not r.get("preserve")
                                     for t in self._pytest_targets(r) if _case_status(before, t) == "passed"})[:12]
        fr = self.freeze("initial freeze", accept_weak, _red_on_original=late)
        return {"started": True, "review": rv, "baseline": b, "freeze": fr, "red": self.red(_pending=pending)}

    @staticmethod
    def _proves_nothing(contract: dict, pending: list, preserve_words: bool = True) -> list[str]:
        """Requirements whose checks all pass before the work, without being about keeping what exists."""
        passing: dict = {}
        for req, _cid, rec in pending:
            passing[req["id"]] = passing.get(req["id"], True) and rec["status"] == "pass"
        return [r["id"] for r in contract.get("requirements", []) if passing.get(r.get("id")) and not r.get("preserve")
                and not (preserve_words and PRESERVE_RX.search(str(r.get("text", ""))))]

    def _read_lock(self):
        """The lock file, or None. A corrupt lock is reported by the auditor, never a crash."""
        self._lock_unreadable = False
        try:
            return read_json(self.lock_path)
        except ValueError:
            self._lock_unreadable = True
            return None

    def build_report(self, run_id: str) -> dict:
        recs = self.ledger.records()
        end_seq = max(r["seq"] for r in recs if r.get("run") == run_id and r.get("type") == "run_end")
        upto = [r for r in recs if r.get("seq", 1 << 30) <= end_seq]
        run_recs = [r for r in upto if r.get("run") == run_id]
        start = next(r for r in run_recs if r.get("type") == "run_start")
        return report.build(start["data"]["contract"], run_recs, upto)

    # ------------------------------------------------------------------ anti-forgery
    def check_report(self) -> dict:
        try:
            rep = read_json(self.report_json)
        except ValueError as e:
            return {"valid": False, "stale": None, "problems": [str(e)]}
        if not rep or not isinstance(rep, dict):
            return {"valid": False, "stale": None, "problems": ["no report.json"]}
        problems = []
        body = {k: v for k, v in rep.items() if k != "digest"}
        if sha256_text(canonical(body)) != rep.get("digest"):
            problems.append("report.json was edited after it was generated (digest mismatch)")
        chain = self.ledger.verify_chain()
        problems += [f"ledger: {p}" for p in chain]
        try:
            again = self.build_report(rep.get("run"))
            if again["digest"] != rep.get("digest"):
                problems.append(f"report.json does not match the evidence ledger (recomputed status: {again['status']})")
        except (StopIteration, ValueError, KeyError, TypeError):
            problems.append(f"run {rep.get('run')} not found in the ledger")
        if self.report_md.exists():
            if self.report_md.read_text(encoding="utf-8") != report.to_markdown(rep):
                problems.append("report.md was edited after generation (it no longer matches report.json)")
        now = regression.fingerprint(regression.file_hashes(self.root, self.config))
        stale = now != rep.get("workspace_fingerprint")
        return {"valid": not problems, "stale": stale, "status": rep.get("status"), "problems": problems,
                "note": "workspace changed since verification: re-run `omniproof run`" if stale else ""}
