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
        "  BLOCKING Q-NO-CHECK [R1]: mandatory requirement has no check: write a test named test_r1_... (or add a check)"]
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


# ------------------------------------------------------------------ acceptance examples count in mutation testing
SLUG_OK = ("def clamp(x, lo, hi):\n    if x < lo:\n        return lo\n    if x > hi:\n        return hi\n    return x\n")


def _clamp_case(project, cases, tests=None):
    files = {"num.py": "def other():\n    return 1\n", "tests/test_other.py": "from num import other\n\ndef test_other():\n    assert other() == 1\n"}
    ws = project(files, contract([{"id": "R1", "text": "implement clamp", "checks": [
        {"verifier": "code", "type": "examples", "args": {"path": "num.py", "function": "clamp", "cases": cases}}]}]))
    ws.baseline()
    ws.freeze()
    write_files(ws.root, {"num.py": "def other():\n    return 1\n\n\n" + SLUG_OK, **(tests or {})})
    return ws.run()


def test_strong_examples_alone_satisfy_mutation_testing(project):
    cases = [{"args": [5, 0, 3], "expect": 3}, {"args": [-1, 0, 3], "expect": 0}, {"args": [2, 0, 3], "expect": 2},
             {"args": [0, 0, 3], "expect": 0}, {"args": [3, 0, 3], "expect": 3}]
    rep = _clamp_case(project, cases)
    assert rep["status"] == "VERIFIED", [f["rule"] for f in rep["audit_findings"]]
    # killed by the examples alone; the two survivors are equivalent (x < lo vs x <= lo returns lo == x)
    weak = [f for f in rep["audit_findings"] if f["rule"] == "AUD-WEAK-TESTS"]
    assert [f["severity"] for f in weak] == ["warning"] and "contract examples caught 3/5" in weak[0]["message"]


def test_weak_examples_are_caught_by_mutation_testing(project):
    rep = _clamp_case(project, [{"args": [2, 0, 3], "expect": 2}])  # only the middle: every bound mutant survives
    assert "AUD-WEAK-TESTS" in rules(rep["audit_findings"], "blocking") and rep["status"] != "VERIFIED"


def test_a_changed_frozen_expectation_escalates_to_the_user(project):
    ws = project(FILES, contract([{"id": "R1", "text": "implement sub", "checks": [
        {**SUB, "args": {**SUB["args"], "cases": [{"args": [5, 3], "expect": 3}]}}]}]))  # the agent's arithmetic slip
    ws.baseline()
    ws.freeze()
    write_files(ws.root, {"calc.py": ADD_PY + "\n\ndef sub(a, b):\n    return a - b\n"})
    ws.contract_path.write_text(json.dumps(contract([{"id": "R1", "text": "implement sub", "checks": [SUB]}])))
    ws.freeze("the expected value was wrong")  # corrected by the agent itself, without the user
    rep = ws.run()
    weak = [f for f in rep["audit_findings"] if f["rule"] == "AUD-CONTRACT-WEAKENED"]
    assert weak and "code.examples" in weak[0]["message"]
    assert rep["next_action"]["action"] == "ESCALATE" and "only the user" in rep["next_action"]["why"]


# ------------------------------------------------------------------ checks the live trial showed were missing
def test_csv_group_checks_a_whole_table_in_one_check(ctx, tmp_path):
    from omniproof.verifiers.calc import CalcVerifier
    write_files(tmp_path, {"v.csv": "id,regiao,valor\n1,Norte,10.50\n2,Nordeste,20\n3,Norte,5\n4,Sul,n/a\n5,Sul,1\n",
                           "r.md": "| Região | Total |\n|---|---|\n| Nordeste | R$ 20,00 |\n| Norte | R$ 15,50 |\n| Sul | 1.00 |\n"})
    a = {"path": "v.csv", "group_by": "regiao", "column": "valor", "claim_file": "r.md", "order": "desc"}
    r = CalcVerifier().run("csv_group", a, ctx)
    assert r.status == "pass", r.summary
    write_files(tmp_path, {"r.md": "| Norte | 15,50 |\n| Nordeste | 20,00 |\n| Sul | 1,00 |\n"})
    assert "order" in CalcVerifier().run("csv_group", a, ctx).summary
    write_files(tmp_path, {"r.md": "| Nordeste | 20,00 |\n| Norte | 15,40 |\n| Sul | 1,00 |\n"})
    r = CalcVerifier().run("csv_group", a, ctx)
    assert r.status == "fail" and "Norte: expected 15.5" in r.summary
    inv = CalcVerifier().run("csv_aggregate", {"path": "v.csv", "column": "valor", "op": "invalid", "claimed": 1}, ctx)
    assert inv.status == "pass"


def test_list_items_counts_and_patterns(ctx, tmp_path):
    from omniproof.verifiers.document import DocumentVerifier
    write_files(tmp_path, {"r.md": "# T\n- a [fonte: x]\n- b [fonte: y]\n\n```\n- not an item\n```\n1. c [fonte: z]\n"})
    v = DocumentVerifier()
    assert v.run("list_items", {"path": "r.md", "exact": 3, "each_matches": r"\[fonte: \w+\]"}, ctx).status == "pass"
    assert "expected exactly 2" in v.run("list_items", {"path": "r.md", "exact": 2}, ctx).summary
    assert v.run("list_items", {"path": "r.md", "each_matches": "zzz"}, ctx).status == "fail"


def test_init_keeps_constraint_sentences_without_a_verb():
    from omniproof.requirements import analyze
    a = analyze("Gere tabela.csv com a tabela SAC. Colunas, nesta ordem: parcela,juros,saldo. "
                "Valores com 2 casas decimais. A soma das amortizações tem de dar exatamente 10000.00.")
    texts = [r["text"] for r in a["requirements"]]
    assert len(texts) == 4 and any("Colunas" in t for t in texts) and any("10000.00" in t for t in texts)


def test_an_ambiguous_thousands_claim_is_read_both_ways(ctx, tmp_path):
    from omniproof.verifiers.calc import CalcVerifier
    write_files(tmp_path, {"r.md": "Clientes: +1.500\nPreço: 2.675\n"})
    v = CalcVerifier()
    ok = v.run("expression", {"expr": "13900-12400", "claim_file": "r.md", "claim_regex": r"Clientes: \+([\d.]+)"}, ctx)
    assert ok.status == "pass" and "thousands" in ok.data["separator"]
    # a real decimal is still a decimal, and a wrong value still fails
    assert v.run("expression", {"expr": "2.675", "claim_file": "r.md", "claim_regex": r"Preço: ([\d.]+)"}, ctx).status == "pass"
    assert v.run("expression", {"expr": "1400", "claim_file": "r.md", "claim_regex": r"Clientes: \+([\d.]+)"}, ctx).status == "fail"
    assert v.run("expression", {"expr": "1500", "locale": "en", "claim_file": "r.md",
                                "claim_regex": r"Clientes: \+([\d.]+)"}, ctx).status == "fail"


def test_mutation_probe_runs_every_test_check_not_only_the_last(project):
    # the last check runs one narrow test node; the strong tests are in another check
    narrow = {"tests/test_narrow.py": "from calc import add\n\ndef test_type():\n    assert isinstance(add(1, 1), int)\n"}
    ws = project({**FILES, **narrow}, contract([
        {"id": "R1", "text": "add works", "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests/test_calc.py"]}}]},
        {"id": "R2", "text": "add returns int", "checks": [
            {"verifier": "code", "type": "pytest", "args": {"args": ["tests/test_narrow.py::test_type"]}}]}]))
    ws.baseline()
    ws.freeze()
    write_files(ws.root, {"calc.py": ADD_PY.replace("    return age >= 18\n", "    limit = 18\n    return age >= limit\n")})
    rep = ws.run()
    assert "AUD-MUTATION-OK" in rules(rep["audit_findings"], "info")
    assert "AUD-WEAK-TESTS" not in rules(rep["audit_findings"], "blocking"), \
        [f["message"] for f in rep["audit_findings"] if f["rule"].startswith("AUD-MUT") or f["rule"] == "AUD-WEAK-TESTS"]


# ------------------------------------------------------------------ found by the hard live tasks (x1, x2)
def test_red_allows_tests_written_first(project):
    ws = project(FILES, contract([{"id": "R1", "text": "implement sub", "checks": [SUB]}]))
    ws.baseline()
    ws.freeze()
    write_files(ws.root, {"tests/test_sub.py": "from calc import sub\n\ndef test_sub():\n    assert sub(5, 3) == 2\n"})
    assert ws.red()["requirements"]["R1"][0]["status"] != "pass"


def test_numbered_rules_are_one_requirement_each_even_on_one_line():
    from omniproof.requirements import analyze
    req = ("No x.py, crie f(). Regras: 1. Até 1.500,00 → 7,5%; de 1.500,01 a 2.800,00 → 9%. "
           "2. Um SKU repetido tem as quantidades somadas. 3. Pedido vazio retorna {}.")
    for text in (req, req.replace("Regras: ", "Regras:\n").replace(". 2.", ".\n2.").replace(". 3.", ".\n3.")):
        by_id = {r["id"]: r["text"] for r in analyze(text)["requirements"]}
        assert len(by_id) == 4, by_id
        # the user's rule numbers are kept (R1 = rule 1); the intro sentence comes after them
        assert by_id["R1"].startswith("Até 1.500,00") and "2.800,00 → 9%" in by_id["R1"]
        assert by_id["R2"].startswith("Um SKU repetido")  # no action verb, still a rule
        assert by_id["R4"].startswith("No x.py")
        assert not any(t.rstrip(":") == "Regras" for t in by_id.values())


def test_triage_counts_requirements_like_init(capsys):
    main(["triage", "Em a.py, faça: 1. regra um aqui. 2. regra dois aqui. 3. regra tres aqui. 4. regra quatro aqui."])
    assert json.loads(capsys.readouterr().out)["level"] == "full"


def test_python_checks_read_utf8_and_lf_even_in_isolated_mode(ctx, tmp_path):
    from omniproof.verifiers.code import CodeVerifier
    write_files(tmp_path, {"r.md": "Total líquido: R$ 1,00\nIgnorados: 1\n"})
    code = "import sys; sys.stdout.write(open('r.md', encoding='utf-8').read())"
    r = CodeVerifier().run("command", {"cmd": ["python", "-I", "-c", code],
                                       "stdout_contains": ["Total líquido: R$ 1,00\nIgnorados: 1"]}, ctx)
    assert r.status == "pass", r.summary


# ------------------------------------------------------------------ fewer tokens: short checks, one `start` call
def test_short_form_checks_expand_and_hash_like_the_long_form(tmp_path):
    from omniproof import contract as C
    long = contract([{"id": "R1", "text": "t", "checks": [SUB]}])
    short = contract([{"id": "R1", "text": "t", "checks": [{"code.examples": SUB["args"]}]}])
    (tmp_path / "a.json").write_text(json.dumps(long), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps(short), encoding="utf-8")
    a, b = C.load(tmp_path / "a.json"), C.load(tmp_path / "b.json")
    assert a == b and C.contract_hash(a) == C.contract_hash(b)
    bad = contract([{"id": "R1", "text": "t", "checks": [{"code.pytest": "tests"}]}])
    assert any("short form" in e for e in C.validate(bad, {"code"})["errors"])


def test_start_does_review_baseline_freeze_and_red_in_one_call(project, capsys):
    ws = project(FILES, contract([{"id": "R1", "text": "implement sub", "checks": [{"code.examples": SUB["args"]}]}]))
    assert main(["--root", str(ws.root), "start"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("started: review ok") and "frozen" in out and "every new check fails before the work" in out
    assert len(out.splitlines()) <= 3
    write_files(ws.root, {"calc.py": ADD_PY + "\n\ndef sub(a, b):\n    return a - b\n"})
    assert main(["--root", str(ws.root), "run"]) == 0
    out = capsys.readouterr().out
    assert "VERIFIED 1: R1" in out and "full report" not in out


def test_start_refuses_a_weak_contract(project, capsys):
    ws = project(FILES, contract([{"id": "R1", "text": "implement sub", "checks": [
        {"code.file_exists": {"paths": ["calc.py"]}}]}]))
    assert main(["--root", str(ws.root), "start"]) == 2
    assert "not started" in capsys.readouterr().out and not ws.lock_path.exists()


def test_start_refuses_a_check_that_cannot_run_before_freezing(project, capsys):
    big = "+".join(["1"] * 450)  # over the expression size limit: the check can never run
    ws = project(FILES, contract([{"id": "R1", "text": "total", "checks": [
        {"calc.expression": {"expr": big, "claimed": 450}}]}]))
    assert main(["--root", str(ws.root), "start"]) == 2
    out = capsys.readouterr().out
    assert "cannot run" in out and "nothing is frozen" in out and not ws.lock_path.exists()


def test_claiming_a_test_written_before_start_is_not_a_false_claim(project):
    ws = project(FILES, contract([{"id": "R1", "text": "implement sub", "checks": [SUB]}]))
    write_files(ws.root, {"tests/test_sub.py": "from calc import sub\n\ndef test_sub():\n    assert sub(5, 3) == 2\n",
                          "notes.txt": "n\n"})
    ws.baseline()
    ws.freeze()
    write_files(ws.root, {"calc.py": ADD_PY + "\n\ndef sub(a, b):\n    return a - b\n"})
    c = json.loads(ws.contract_path.read_text(encoding="utf-8"))
    c["claims"] = {"files_modified": ["calc.py", "tests/test_sub.py"], "statements": []}
    ws.contract_path.write_text(json.dumps(c), encoding="utf-8")
    rep = ws.run()
    assert "AUD-FALSE-CLAIM-FILES" not in rules(rep["audit_findings"])
    c["claims"]["files_modified"].append("notes.txt")  # a non-test file that did not change is still caught
    ws.contract_path.write_text(json.dumps(c), encoding="utf-8")
    assert "AUD-FALSE-CLAIM-FILES" in rules(ws.run()["audit_findings"], "blocking")


def test_init_reads_the_request_from_stdin(project, capsys, monkeypatch):
    import io
    ws = project(FILES, None)
    monkeypatch.setattr("sys.stdin", io.StringIO("Em calc.py, crie sub(a, b):\n1. sub(5, 3) -> 2\n2. sub(0, 0) -> 0\n"))
    assert main(["--root", str(ws.root), "init", "-"]) == 0
    c = json.loads(ws.contract_path.read_text(encoding="utf-8"))
    assert c["task"].startswith("Em calc.py") and len(c["requirements"]) >= 2


def test_init_stdin_is_read_as_utf8_whatever_the_console_code_page(project, monkeypatch):
    import io
    ws = project(FILES, None)
    text = "Em calc.py, crie sub(a, b) que devolve a diferença; mês e ação: sub(5, 3) -> 2\n"
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(text.encode("utf-8")), encoding="cp1252"))
    assert main(["--root", str(ws.root), "init", "-"]) == 0
    assert json.loads(ws.contract_path.read_text(encoding="utf-8"))["task"] == text.strip()
