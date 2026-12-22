"""Final Proof Report: a pure function of (contract, ledger). Anyone can recompute it."""
from __future__ import annotations

from .classifier import PROFILES
from .contract import contract_hash
from .evidence import counts_as_proof
from .util import canonical, sha256_text

VERIFIED, PARTIAL, UNVERIFIED = "VERIFIED", "PARTIALLY_VERIFIED", "UNVERIFIED"
R_VERIFIED, R_FAILED, R_UNVERIFIED = "VERIFIED", "FAILED", "UNVERIFIED"


def requirement_status(req: dict, recs: list[dict], blocking: list[dict]) -> tuple[str, str]:
    declared_none = [c for c in req.get("checks", []) if c.get("verifier") == "none"]
    if not recs:
        why = declared_none[0].get("reason") if declared_none else "no checks defined"
        return R_UNVERIFIED, f"no evidence ({why})"
    statuses = [r.get("status") for r in recs]
    if "fail" in statuses:
        return R_FAILED, "; ".join(r.get("summary", "") for r in recs if r.get("status") == "fail")[:400]
    if any(s in ("error", "unverifiable") for s in statuses):
        return R_UNVERIFIED, "; ".join(r.get("summary", "") for r in recs if r.get("status") != "pass")[:400]
    if declared_none:
        return R_UNVERIFIED, "part of the requirement has no automatic verifier: " + declared_none[0].get("reason", "")
    if not all(counts_as_proof(r) for r in recs):
        judged = [r for r in recs if r.get("kind") == "inferred"]
        if judged:
            return R_UNVERIFIED, ("only an opinion (inferred, never proof): "
                                  + "; ".join(r.get("summary", "") for r in judged))[:400]
        return R_UNVERIFIED, "evidence is not engine-observed"
    if blocking:
        return R_UNVERIFIED, "audit: " + "; ".join(f["rule"] for f in blocking)
    return R_VERIFIED, "; ".join(r.get("summary", "") for r in recs)[:400]


def decide(contract: dict, run_recs: list[dict]) -> dict:
    """Single source of truth for the verdict."""
    checks = [r for r in run_recs if r.get("type") == "check"]
    audit = next((r for r in reversed(run_recs) if r.get("type") == "audit"), None)
    regression = next((r for r in reversed(run_recs) if r.get("type") == "regression"), None)
    findings = list((audit or {}).get("data", {}).get("findings", []))
    findings += list((regression or {}).get("data", {}).get("findings", []))
    blocking = [f for f in findings if f.get("severity") == "blocking"]
    reqs = []
    for req in contract.get("requirements", []):
        rid = req.get("id")
        recs = [c for c in checks if c.get("requirement") == rid]
        rb = [f for f in blocking if f.get("requirement") == rid]
        st, why = requirement_status(req, recs, rb)
        reqs.append({"id": rid, "text": req.get("text"), "mandatory": req.get("mandatory", True), "status": st,
                     "reason": why, "evidence": [{"check_id": r.get("check_id"), "verifier": r.get("verifier"),
                                                  "type": r.get("check_type"), "status": r.get("status"),
                                                  "summary": r.get("summary"), "hash": r.get("hash")[:12]} for r in recs]})
    mand = [r for r in reqs if r["mandatory"]]
    global_blocking = [f for f in blocking if not f.get("requirement")]
    if audit is None:
        global_blocking.append({"severity": "blocking", "rule": "RPT-NO-AUDIT", "message": "the adversarial audit did not run"})
    all_mand_ok = bool(mand) and all(r["status"] == R_VERIFIED for r in mand)
    any_mand_ok = any(r["status"] == R_VERIFIED for r in mand)
    if all_mand_ok and not global_blocking:
        status = VERIFIED
    elif any_mand_ok:
        status = PARTIAL
    else:
        status = UNVERIFIED
    return {"status": status, "requirements": reqs, "findings": findings, "global_blocking": global_blocking,
            "regression": (regression or {}).get("data")}


# blocking findings that more work cannot fix: only the user can approve, decide or restore
USER_ONLY = {"AUD-CONTRACT-WEAKENED": "approve the changed criteria (then re-freeze with \"user-approved: ...\") or keep the original",
             "AUD-INJECTION": "decide how to treat the injected instructions",
             "AUD-CONTRACT-NOT-FROZEN": "the criteria were never frozen before the work: show them to the user and, if "
                                        "they confirm, freeze with \"user-approved: ...\"",
             "AUD-FROZEN-AFTER-WORK": "the criteria were frozen after the work started: show them to the user and, if "
                                      "they confirm, re-freeze with \"user-approved: ...\"",
             "AUD-NO-REFERENCE": "give the official test suite or text of the standard, or agree to claim only the cases "
                                 "tested",
             "AUD-LEDGER-INTEGRITY": "the evidence was altered: start a clean verification",
             "AUD-CONTRACT-LOCK-REMOVED": "the frozen criteria were removed: restore them",
             "AUD-CONTRACT-LOCK-MISMATCH": "the lock file was edited: restore it",
             "AUD-CONTRACT-LOCK-CORRUPT": "the lock file is corrupt: restore it"}


def next_action(status: str, findings: list[dict], pending: list[dict], runs_so_far: int, max_runs) -> dict:
    """What the agent should do now. Deterministic, so it is part of the proof, not advice the agent can reword."""
    if status == VERIFIED:
        return {"action": "STOP", "why": "every mandatory requirement is proven. Do not keep polishing: offer other ideas "
                                         "to the user as follow-ups instead of doing them now."}
    left = (max_runs - runs_so_far) if isinstance(max_runs, int) else None
    user = [f for f in findings if f.get("severity") == "blocking" and f.get("rule") in USER_ONLY]
    if user and all(f["rule"] == "AUD-NO-REFERENCE" for f in user):
        # nothing the agent does resolves this one, but the rest of the work must be finished before asking
        waiting = {f.get("requirement") for f in user}
        rest = [f for f in findings if f.get("severity") == "blocking" and f not in user] + \
               [p for p in pending if p["id"] not in waiting]
        user = [] if rest else user
        findings = [f for f in findings if f.get("rule") != "AUD-NO-REFERENCE"] if rest else findings
        pending = [p for p in pending if p["id"] not in waiting] if rest else pending
    if user:
        return {"action": "ESCALATE", "why": f"{user[0]['rule']}: only the user can resolve it: {USER_ONLY[user[0]['rule']]}. "
                                              "Ask them; do not work around it.", "runs_left": left}
    if any(f.get("rule") == "AUD-NO-PROGRESS" for f in findings) or left == 0:
        return {"action": "ESCALATE", "why": ("no verification runs left" if left == 0 else
                                              "the same blocking findings as the previous run")
                + ": report the current state and the pending items to the user and let them decide.", "runs_left": left}
    old_tests = {"REG-BROKEN-TESTS", "REG-REWRITTEN-ASSERTIONS"}
    waiting = {p["id"] for p in pending}
    blocking = {f.get("rule") for f in findings if f.get("severity") == "blocking"
                and not (f.get("rule") == "AUD-NO-PROOF" and f.get("requirement") in waiting)}
    if blocking and blocking <= old_tests and all("passed before now fail" in str(p.get("reason")) for p in pending):
        # everything asked for is proven and only an old test disagrees. An agent cannot tell the user's real wish from
        # a test alone, and "FIX" made it rewrite the test or burn runs
        return {"action": "FIX", "why": "everything else is proven. Go through the failing old tests one by one: find the sentence of the "
                "request each one contradicts. No such sentence → your change broke it, fix the code. A real contradiction → "
                "leave the test as it was, stop, and tell the user: which test, what it expects, that sentence. They decide.", "old_test_conflict": True,
                "items": sorted(blocking), "runs_left": left}
    todo = [f"{f['rule']}{' ('+f['requirement']+')' if f.get('requirement') else ''}" for f in findings
            if f.get("severity") == "blocking"]
    todo += [f"{p['id']} {p['status']}" for p in pending if not any(p["id"] in t for t in todo)]
    return {"action": "FIX", "why": "fix only these, then run again; anything else is out of scope",
            "items": todo[:8], "runs_left": left}


def build(contract: dict, run_recs: list[dict], all_recs: list[dict]) -> dict:
    """all_recs must be the ledger up to (and including) this run's run_end record."""
    d = decide(contract, run_recs)
    start = next((r for r in run_recs if r.get("type") == "run_start"), {})
    end = next((r for r in run_recs if r.get("type") == "run_end"), {})
    ledger_head = end.get("hash", "")
    plan_state = (start.get("data") or {}).get("plan_state")
    contract = (start.get("data") or {}).get("contract") or contract  # the contract as it was verified
    # failures found in earlier runs and fixed in this one
    latest = {(r.get("check_id")): r.get("status") for r in run_recs if r.get("type") == "check"}
    earlier_fail = {}
    for r in all_recs:
        if r.get("type") == "check" and r.get("run") != start.get("run") and r.get("status") == "fail":
            earlier_fail[r.get("check_id")] = r.get("summary")
    fixed = [{"check_id": k, "was": v} for k, v in earlier_fail.items() if latest.get(k) == "pass"]
    failures = [{"check_id": r.get("check_id"), "requirement": r.get("requirement"), "summary": r.get("summary")}
                for r in run_recs if r.get("type") == "check" and r.get("status") in ("fail", "error")]
    pending = [{"id": r["id"], "status": r["status"], "reason": r["reason"]} for r in d["requirements"] if r["status"] != R_VERIFIED]
    tests = [{"check_id": r.get("check_id"), "status": r.get("status"), "argv": (r.get("data") or {}).get("argv"),
              "counts": (r.get("data") or {}).get("counts")}
             for r in run_recs if r.get("type") == "check" and r.get("check_type") in ("pytest", "command", "mutation")]
    category = contract.get("category", "general")
    limits = list(PROFILES.get(category, PROFILES["general"])["limits"])
    for r in d["requirements"]:
        for c in next((q.get("checks", []) for q in contract.get("requirements", []) if q.get("id") == r["id"]), []):
            if c.get("verifier") == "none":
                limits.append(f"{r['id']}: no automatic verifier — {c.get('reason')}")
    for f in d["findings"]:
        if f.get("rule") in ("REG-NO-TEST-BASELINE", "AUD-CONTRACT-NOT-FROZEN", "AUD-CLAIMS-UNCHECKED"):
            limits.append(f["message"])
    # choices the agent made alone (nobody to ask) are part of what was verified: the user must see them
    for dec in contract.get("decisions") or []:
        ans = str(dec.get("answer", "")) if isinstance(dec, dict) else str(dec)
        if ans.lower().startswith(("assumed", "assumido", "suposto")):
            q = str(dec.get("question", "")).strip() if isinstance(dec, dict) else ""
            limits.append(f"decided without the user: {(q + ' → ') if q else ''}{ans}"[:300])
    limits.append("checks are only as strong as the contract: requirements the contract omits are not verified")
    steps = []
    for sid, st in ((plan_state or {}).get("steps") or {}).items():
        steps.append({"step": sid, "attempts": st.get("attempts", 0), "done": st.get("done", False),
                      "history": st.get("history", [])[-3:], "evidence_kind": "claimed"})
    reg = d["regression"] or {}
    freezes = [r for r in all_recs if r.get("type") == "freeze"]
    weak = (freezes[-1].get("data") or {}).get("accepted_weak") if freezes else ""
    if weak:
        limits.append(f"the contract was frozen with blocking review findings, accepted as: {weak}")
    h = contract_hash(contract)
    red: dict[str, dict] = {}
    for r in all_recs:
        if r.get("type") == "red" and r.get("contract_hash") == h:
            red.setdefault(r.get("requirement"), {})[r.get("check_id")] = r.get("status")
    for r in d["requirements"]:
        got = red.get(r["id"])
        r["before_work"] = None if not got else ("passed" if all(s == "pass" for s in got.values()) else "failed")
    runs_so_far = len([r for r in all_recs if r.get("type") == "run_start"])
    report = {
        "schema": "omniproof/report@1",
        "status": d["status"],
        "objective": contract.get("task"),
        "category": category,
        "run": start.get("run"), "started": start.get("ts"), "finished": end.get("ts"),
        "workspace_fingerprint": (start.get("data") or {}).get("fingerprint"),
        "contract_hash": (start.get("data") or {}).get("contract_hash"),
        "requirements": d["requirements"],
        "steps_executed": steps,
        "files_modified": {"changed": reg.get("changed", []), "added": reg.get("added", []), "deleted": reg.get("deleted", [])},
        "tests_run": tests,
        "failures_found": failures,
        "failures_fixed": fixed,
        "audit_findings": d["findings"],
        "global_blocking": d["global_blocking"],
        "pending": pending,
        "limitations": limits,
        "attempts": {"runs_so_far": runs_so_far},
        "next_action": next_action(d["status"], d["findings"], pending, runs_so_far,
                                   (start.get("data") or {}).get("max_verify_runs")),
        "agent_claims": contract.get("claims", {}),
        "ledger_head": ledger_head,
    }
    report["digest"] = sha256_text(canonical(report))
    return report


ICON = {"VERIFIED": "✅", "FAILED": "❌", "UNVERIFIED": "⚠️", "PARTIALLY_VERIFIED": "🟡"}


def to_markdown(rep: dict) -> str:
    L = [f"# OMNIPROOF report — {ICON.get(rep['status'], '')} {rep['status']}", "",
         f"**Objective:** {rep['objective']}", f"**Category:** {rep['category']} · **Run:** {rep['run']} · "
         f"**Runs so far:** {rep['attempts']['runs_so_far']}", ""]
    na = rep.get("next_action") or {}
    if na:
        L += [f"**Next action: {na['action']}** — {na['why']}"]
        L += [f"- {x}" for x in na.get("items", [])]
        L += [""]
    L += ["## Requirements", "", "| ID | Mandatory | Status | Before the work | Evidence / reason |", "|---|---|---|---|---|"]
    for r in rep["requirements"]:
        L.append(f"| {r['id']} | {'yes' if r['mandatory'] else 'no'} | {ICON.get(r['status'], '')} {r['status']} | "
                 f"{r.get('before_work') or '—'} | {str(r['reason']).replace('|', '/')[:220]} |")
    blocking = [f for f in rep["audit_findings"] if f.get("severity") == "blocking"] + \
               [f for f in rep["global_blocking"] if f.get("rule") == "RPT-NO-AUDIT"]
    if blocking:
        L += ["", "## Blocking findings", ""] + [f"- **{f['rule']}**{' ('+f['requirement']+')' if f.get('requirement') else ''}: {f['message']}" for f in blocking]
    warns = [f for f in rep["audit_findings"] if f.get("severity") == "warning"]
    if warns:
        L += ["", "## Warnings", ""] + [f"- {f['rule']}: {f['message']}" for f in warns]
    fm = rep["files_modified"]
    if any(fm.values()):
        L += ["", "## Files modified (observed vs baseline)", "",
              f"- changed: {fm['changed'] or '—'}", f"- added: {fm['added'] or '—'}", f"- deleted: {fm['deleted'] or '—'}"]
    notes = [f for f in rep["audit_findings"] if f.get("severity") == "info"]
    if notes:
        L += ["", "## Audit notes", ""] + [f"- {f['rule']}: {f['message']}" for f in notes]
    if rep["tests_run"]:
        L += ["", "## Tests / commands executed by the verifier", ""]
        for t in rep["tests_run"]:
            shown = [a for a in map(str, (t['argv'] or [])) if not a.startswith("--junitxml")]
            L.append(f"- {t['check_id']}: {t['status']} — `{' '.join(shown)[:120]}` {t['counts'] or ''}")
    if rep["failures_fixed"]:
        L += ["", "## Failures fixed since earlier runs", ""] + [f"- {f['check_id']}: {f['was']}" for f in rep["failures_fixed"]]
    if rep["steps_executed"]:
        L += ["", "## Plan steps (reported by the agent — `claimed`, not proof)", ""]
        L += [f"- {s['step']}: {'done' if s['done'] else 'not done'}, failed attempts {s['attempts']}" for s in rep["steps_executed"]]
    if rep["pending"]:
        L += ["", "## Pending", ""] + [f"- {p['id']} ({p['status']}): {p['reason'][:200]}" for p in rep["pending"]]
    L += ["", "## Limitations of this verification", ""] + [f"- {x}" for x in rep["limitations"]]
    L += ["", f"<sub>digest `{rep['digest'][:16]}` · ledger head `{rep['ledger_head'][:16]}` · "
              f"workspace `{(rep['workspace_fingerprint'] or '')[:16]}` — check with `omniproof check-report`</sub>", ""]
    return "\n".join(L)
