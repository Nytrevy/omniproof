"""Feedback-driven features: review the contract before the work, red first, scope, and a deterministic stop rule."""
from __future__ import annotations

import json

import pytest

from conftest import ADD_PY, STRONG_TESTS, contract, write_files
from omniproof.cli import main
from omniproof.engine import ContractError
from omniproof.quality import review

SUB = {"verifier": "code", "type": "examples",
       "args": {"path": "calc.py", "function": "sub", "cases": [{"args": [5, 3], "expect": 2}]}}
ADD_OK = {"verifier": "code", "type": "examples",
          "args": {"path": "calc.py", "function": "add", "cases": [{"args": [2, 3], "expect": 5}]}}
FILES = {"calc.py": ADD_PY, "tests/test_calc.py": STRONG_TESTS}


def rules(findings, severity=None):
    return {f["rule"] for f in findings if severity is None or f["severity"] == severity}


# ------------------------------------------------------------------ contract review (garbage in)
def test_review_blocks_contracts_that_cannot_prove_behaviour():
    c = contract([
        {"id": "R1", "text": "implement sub that returns a - b", "checks": [
            {"verifier": "code", "type": "file_contains", "args": {"path": "calc.py", "pattern": "def sub"}}]},
        {"id": "R2", "text": "tests pass", "checks": [{"verifier": "code", "type": "command", "args": {"cmd": ["echo", "ok"]}}]},
        {"id": "R3", "text": "handle negative numbers", "checks": []}])
    f = review(c)
    assert {"Q-STRUCTURAL-ONLY", "Q-TRIVIAL-CHECK", "Q-NO-CHECK"} <= rules(f, "blocking")


def test_review_is_quiet_on_a_good_contract():
    c = contract([{"id": "R1", "text": "implement sub that returns a - b", "checks": [SUB]}],
                 task='Add sub to calc.py: sub(5, 3) -> 2')
    assert review(c) == []


@pytest.mark.parametrize("req,task,rule", [
    ({"id": "R1", "text": "make the parser fast", "checks": [SUB]}, "x", "Q-VAGUE"),
    ({"id": "R1", "text": "deixar o relatório completo", "checks": [SUB]}, "x", "Q-VAGUE"),
    ({"id": "R1", "text": "sub works", "checks": [{"verifier": "none", "reason": "manual"}]}, "x", "Q-UNCHECKABLE"),
    ({"id": "R1", "text": "sub works", "checks": [{"verifier": "code", "type": "pytest", "args": {}}]},
     "Add sub: sub(5, 3) -> 2", "Q-EXAMPLES-UNUSED"),
])
def test_review_warnings(req, task, rule):
    assert rule in rules(review(contract([req], task=task)), "warning")


def test_examples_in_the_request_count_as_used_when_a_check_has_them():
    c = contract([{"id": "R1", "text": "sub works", "checks": [SUB]}], task="Add sub: sub(5, 3) -> 2")
    assert "Q-EXAMPLES-UNUSED" not in rules(review(c))


def test_open_questions_need_recorded_decisions():
    analysis = {"ambiguities": [{"question": "Define a measurable criterion for fast"}]}
    c = contract([{"id": "R1", "text": "sub works", "checks": [SUB]}])
    assert "Q-OPEN-QUESTIONS" in rules(review(c, analysis))
    c["decisions"] = [{"question": "fast?", "answer": "under 200 ms for 10k rows"}]
    assert "Q-OPEN-QUESTIONS" not in rules(review(c, analysis))


def test_error_path_reminder_is_only_info():
    c = contract([{"id": "R1", "text": "sub raises ValueError for strings", "checks": [SUB]}])
    assert rules(review(c), "info") == {"Q-ERROR-PATH"} and not rules(review(c), "warning")


def test_freeze_refuses_a_weak_contract_unless_the_user_accepted_it(project):
    weak = contract([{"id": "R1", "text": "implement sub", "checks": [
        {"verifier": "code", "type": "file_exists", "args": {"path": "calc.py"}}]}])
    ws = project(FILES, weak)
    with pytest.raises(ContractError, match="Q-STRUCTURAL-ONLY"):
        ws.freeze()
    assert not ws.lock_path.exists()
    out = ws.freeze(accept_weak="user: only checking the file is there for now")
    assert "Q-STRUCTURAL-ONLY" in rules(out["review"])
    write_files(ws.root, {"calc.py": ADD_PY + "\n\ndef sub(a, b):\n    return a - b\n"})
    rep = ws.run()
    assert any("only checking the file" in x for x in rep["limitations"]) and rep["status"] != "VERIFIED"


def test_contract_fields_are_validated(project):
    ws = project(FILES, {**contract([{"id": "R1", "text": "sub", "checks": [SUB], "preserve": "yes"}]),
                         "decisions": [{"question": "q"}], "scope": {"paths": []}})
    errors = " ".join(ws.validate()["errors"])
    assert "decisions" in errors and "scope" in errors and "preserve" in errors


def test_cli_review_exit_codes(project, capsys):
    ws = project(FILES, contract([{"id": "R1", "text": "implement sub", "checks": []}]))
    assert main(["--root", str(ws.root), "review"]) == 2
    assert capsys.readouterr().out.splitlines()[:2] == [
        "review: BLOCKED (1 blocking, 0 warning(s))",
        "  BLOCKING Q-NO-CHECK [R1]: mandatory requirement has no check: it can never be VERIFIED"]
    assert main(["--root", str(ws.root), "--json", "review"]) == 2
    assert json.loads(capsys.readouterr().out)["findings"][0]["rule"] == "Q-NO-CHECK"
    ws.contract_path.write_text(json.dumps(contract([{"id": "R1", "text": "implement sub", "checks": [SUB]}])))
    assert main(["--root", str(ws.root), "review"]) == 0


# ------------------------------------------------------------------ red first (TDD)
def test_red_first_new_behaviour_fails_before_and_passes_after(project):
    ws = project(FILES, contract([{"id": "R1", "text": "implement sub", "checks": [SUB]}]))
    ws.baseline()
    ws.freeze()
    red = ws.red()
    assert red["already_passing"] == [] and red["requirements"]["R1"][0]["status"] != "pass"
    write_files(ws.root, {"calc.py": ADD_PY + "\n\ndef sub(a, b):\n    return a - b\n"})
    rep = ws.run()
    assert rep["status"] == "VERIFIED" and rep["requirements"][0]["before_work"] == "failed"
    assert "AUD-NOT-RED-FIRST" not in rules(rep["audit_findings"])
    assert ws.check_report()["valid"]


def test_red_first_flags_checks_that_already_pass(project):
    ws = project(FILES, contract([{"id": "R1", "text": "fix add", "checks": [ADD_OK]},
                                  {"id": "R2", "text": "add keeps working", "preserve": True, "checks": [ADD_OK]}]))
    ws.baseline()
    ws.freeze()
    assert ws.red()["already_passing"] == ["R1"]
    rep = ws.run()
    found = [f for f in rep["audit_findings"] if f["rule"] == "AUD-NOT-RED-FIRST"]
    assert [f["requirement"] for f in found] == ["R1"] and found[0]["severity"] == "warning"
    assert rep["requirements"][1]["before_work"] == "passed"


def test_red_needs_a_frozen_contract_and_an_untouched_workspace(project):
    ws = project(FILES, contract([{"id": "R1", "text": "implement sub", "checks": [SUB]}]))
    with pytest.raises(ContractError, match="freeze"):
        ws.red()
    ws.baseline()
    ws.freeze()
    write_files(ws.root, {"calc.py": ADD_PY + "\n# started\n"})
    with pytest.raises(ContractError, match="work has started"):
        ws.red()


def test_red_records_never_count_as_proof(project):
    ws = project(FILES, contract([{"id": "R1", "text": "fix add", "checks": [ADD_OK]}]))
    ws.baseline()
    ws.freeze()
    ws.red()  # passes before the work: still not evidence for the run
    recs = [r for r in ws.ledger.records() if r.get("type") == "red"]
    from omniproof.evidence import counts_as_proof
    assert recs and not any(counts_as_proof(r) for r in recs)


def test_red_results_of_an_older_contract_are_ignored(project):
    ws = project(FILES, contract([{"id": "R1", "text": "fix add", "checks": [ADD_OK]}]))
    ws.baseline()
    ws.freeze()
    ws.red()
    c = json.loads(ws.contract_path.read_text())
    c["requirements"][0]["checks"].append(SUB)
    ws.contract_path.write_text(json.dumps(c))
    ws.freeze("added a check")
    write_files(ws.root, {"calc.py": ADD_PY + "\n\ndef sub(a, b):\n    return a - b\n"})
    rep = ws.run()
    assert "AUD-NOT-RED-FIRST" not in rules(rep["audit_findings"]) and rep["requirements"][0]["before_work"] is None


# ------------------------------------------------------------------ scope and the stop rule (rabbit holes)
def test_changes_outside_the_scope_are_reported(project):
    c = {**contract([{"id": "R1", "text": "implement sub", "checks": [SUB]}]), "scope": {"paths": ["calc.py", "tests/*"]}}
    ws = project(FILES, c)
    ws.baseline()
    ws.freeze()
    write_files(ws.root, {"calc.py": ADD_PY + "\n\ndef sub(a, b):\n    return a - b\n", "docs/notes.md": "while I was here"})
    rep = ws.run()
    f = [x for x in rep["audit_findings"] if x["rule"] == "AUD-OUT-OF-SCOPE"]
    assert f and f[0]["message"].split(": ", 1)[1].startswith("['docs/notes.md']. ")


def test_verified_means_stop(project):
    ws = project(FILES, contract([{"id": "R1", "text": "implement sub", "checks": [SUB]}]))
    ws.baseline()
    ws.freeze()
    write_files(ws.root, {"calc.py": ADD_PY + "\n\ndef sub(a, b):\n    return a - b\n"})
    rep = ws.run()
    assert rep["next_action"]["action"] == "STOP" and "**Next action: STOP**" in ws.report_md.read_text(encoding="utf-8")


def test_fix_lists_only_what_blocks_and_repeating_it_escalates(project):
    ws = project(FILES, contract([{"id": "R1", "text": "implement sub", "checks": [SUB]}]), {"limits": {"max_verify_runs": 5}})
    ws.baseline()
    ws.freeze()
    write_files(ws.root, {"calc.py": ADD_PY + "\n\ndef sub(a, b):\n    return a + b\n"})
    first = ws.run()
    assert first["next_action"]["action"] == "FIX" and any("R1" in i for i in first["next_action"]["items"])
    assert first["next_action"]["runs_left"] == 4
    write_files(ws.root, {"calc.py": ADD_PY + "\n\ndef sub(a, b):\n    return b + a\n"})  # a "fix" that changes nothing
    second = ws.run()
    assert "AUD-NO-PROGRESS" in rules(second["audit_findings"], "warning")
    assert second["next_action"]["action"] == "ESCALATE"
    write_files(ws.root, {"calc.py": ADD_PY + "\n\ndef sub(a, b):\n    return a - b\n"})
    assert ws.run()["next_action"]["action"] == "STOP"


def test_last_run_escalates(project):
    ws = project(FILES, contract([{"id": "R1", "text": "implement sub", "checks": [SUB]}]), {"limits": {"max_verify_runs": 1}})
    ws.baseline()
    ws.freeze()
    rep = ws.run()
    assert rep["next_action"] == {"action": "ESCALATE", "why": rep["next_action"]["why"], "runs_left": 0}


# ------------------------------------------------------------------ stale bytecode (found while testing the stop rule)
def test_examples_never_run_a_stale_pyc_and_leave_no_cache_in_the_project(project, ctx, tmp_path):
    import os
    from omniproof.verifiers.code import CodeVerifier
    write_files(tmp_path, {"calc.py": "def sub(a, b):\n    return a + b\n"})
    st = os.stat(tmp_path / "calc.py")
    args = SUB["args"]
    assert CodeVerifier().run("examples", args, ctx).status == "fail"
    # same size, same mtime: exactly what a quick edit looks like to Python's bytecode cache
    write_files(tmp_path, {"calc.py": "def sub(a, b):\n    return a - b\n"})
    os.utime(tmp_path / "calc.py", ns=(st.st_atime_ns, st.st_mtime_ns))
    assert CodeVerifier().run("examples", args, ctx).status == "pass"
    assert not list(tmp_path.rglob("*.pyc"))


def test_test_runs_leave_no_bytecode_in_the_project(project):
    ws = project(FILES, contract([{"id": "R1", "text": "add works", "checks": [
        {"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}}]}]))
    ws.baseline()
    ws.freeze()
    assert ws.run()["status"] == "VERIFIED"
    assert not list(ws.root.rglob("*.pyc"))


def test_global_options_work_after_the_command_too(tmp_path, capsys):
    assert main(["triage", "Explique o que é uma API", "--root", str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["level"] == "skip"
    assert main(["--root", str(tmp_path), "triage", "Explique o que é uma API"]) == 0
