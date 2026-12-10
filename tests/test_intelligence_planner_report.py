import random

import pytest

from omniproof.classifier import classify, triage
from omniproof.contract import validate, weakening
from omniproof.planner import record, validate_plan
from omniproof.report import decide
from omniproof.requirements import analyze

NAMES = {"code", "calc", "research", "document", "skill", "security"}


@pytest.mark.parametrize("text,cat", [
    ("Corrigir o bug na função parse_price em price.py e adicionar testes", "software"),
    ("Calcule os juros compostos de um investimento de R$ 1000 a 1% ao mês", "calculation"),
    ("Pesquise fontes sobre adoção de IA e cite os estudos", "research"),
    ("Create a SKILL.md for an agent skill that formats CSV", "skill"),
    ("Audit the auth module for secret leaks and injection vulnerabilities", "security"),
    ("Escreva um post de blog divertido sobre café", "content"),
    ("Olá, tudo bem?", "general"),
])
def test_classify(text, cat):
    assert classify(text)["category"] == cat


def test_triage_levels():
    assert triage("O que é um decorator em Python?")["level"] in ("skip", "light")
    assert triage("Explique o que é uma API REST")["level"] == "skip"
    assert triage("Delete the old production database tables and deploy the migration")["level"] == "full"
    assert triage("Calcule a parcela do financiamento")["level"] == "full"


def test_analyze_splits_modality_and_ambiguity():
    a = analyze("Implementar mul(a,b) em calc.py que deve retornar o produto; testes rápidos são opcionais.\n"
                "- O relatório deve ser bom e completo\n- Se possível, gerar gráfico")
    reqs = a["requirements"]
    assert len(reqs) == 4
    assert reqs[0]["mandatory"] and not reqs[1]["mandatory"] and not reqs[3]["mandatory"]
    assert "rapido" in reqs[1]["vague_terms"]
    assert {"bom", "completo"} <= set(reqs[2]["vague_terms"])
    assert a["ambiguities"] and a["contract_draft"]["requirements"][0]["checks"] == []
    assert any(c["type"] == "python_syntax" for c in reqs[0]["suggested_checks"])


def test_analyze_never_returns_nothing():
    a = analyze("hmm")
    assert len(a["requirements"]) == 1 and a["ambiguities"]


def test_contract_validation():
    ok = {"schema": "omniproof/contract@1", "task": "t", "requirements": [
        {"id": "R1", "text": "x", "checks": [{"verifier": "code", "type": "pytest", "args": {}}]}]}
    assert validate(ok, NAMES, {"code": {"pytest"}})["errors"] == []
    bad = {"task": "", "requirements": [
        {"id": "R1", "text": "x", "checks": [{"verifier": "magic", "type": "x"}]},
        {"id": "R1", "text": "", "mandatory": False, "checks": [{"verifier": "none"}]},
        {"id": "R3", "text": "y", "checks": [{"verifier": "code", "type": "nope"}]}]}
    errs = " ".join(validate(bad, NAMES, {"code": {"pytest"}})["errors"])
    for frag in ("task", "unknown verifier", "duplicate", "'text'", "requires a 'reason'", "no check type"):
        assert frag in errs, frag
    assert "at least one requirement must be mandatory" in " ".join(
        validate({"task": "t", "requirements": [{"id": "R1", "text": "x", "mandatory": False}]}, NAMES)["errors"])


def test_weakening_detection():
    old = {"requirements": [{"id": "R1", "mandatory": True, "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}}]},
                            {"id": "R2", "checks": []}]}
    new = {"requirements": [{"id": "R1", "mandatory": False, "checks": [{"verifier": "code", "type": "file_exists", "args": {"path": "a"}}]}]}
    w = " ".join(weakening(old, new))
    assert "R2 removed" in w and "mandatory to optional" in w and "check(s) removed" in w
    assert weakening(old, old) == []


def test_plan_validation_and_replanning(tmp_path):
    plan = {"steps": [{"id": "S1", "action": "write test"}, {"id": "S2", "action": "fix", "depends_on": ["S1"], "risk": "high"},
                      {"id": "S3", "action": "delete old module", "depends_on": ["S1"]},
                      {"id": "S4", "action": "docs", "depends_on": ["S2", "S3"], "requirements": ["R1"]}]}
    v = validate_plan(plan, {"requirements": [{"id": "R1"}, {"id": "R2"}]})
    assert v["ok"] and v["parallel_layers"] == [["S1"], ["S2", "S3"], ["S4"]]
    assert v["needs_authorization"] == ["S3"] and v["high_risk"] == ["S2"] and v["uncovered_requirements"] == ["R2"]
    assert v["model_hint"]["S1"] == "economical" and v["model_hint"]["S2"] == "capable"
    cyc = validate_plan({"steps": [{"id": "A", "depends_on": ["B"]}, {"id": "B", "depends_on": ["A"]}, {"id": "C", "depends_on": ["Z"]}]})
    assert not cyc["ok"] and any("cycle" in e for e in cyc["errors"]) and any("unknown" in e for e in cyc["errors"])
    st = tmp_path / "state.json"
    d1 = record(st, plan, "S1", "failed", "a", 2)
    assert d1["action"] == "retry_with_new_approach" and set(d1["blocked_steps"]) == {"S2", "S3", "S4"}
    assert record(st, plan, "S1", "failed", "b", 2)["action"] == "escalate"
    with pytest.raises(ValueError):
        record(st, plan, "S9", "done", "", 2)


# ---------------------------------------------------------------- the central invariant
def _rec(req, status, kind="observed", source="verifier:code"):
    return {"type": "check", "requirement": req, "status": status, "kind": kind, "source": source,
            "check_id": f"{req}.c", "hash": "0" * 64}


def test_never_verified_without_proof_fuzz():
    rng = random.Random(1234)
    for _ in range(3000):
        n = rng.randint(1, 4)
        reqs = [{"id": f"R{i}", "text": "t", "mandatory": rng.random() < 0.7, "checks": [{}]} for i in range(n)]
        recs = [{"type": "run_start"}]
        for r in reqs:
            for _ in range(rng.randint(0, 2)):
                recs.append(_rec(r["id"], rng.choice(["pass", "pass", "pass", "fail", "error", "unverifiable"]),
                                 rng.choice(["observed", "observed", "claimed"]), rng.choice(["verifier:code", "verifier:code", "agent"])))
        findings = []
        if rng.random() < 0.3:
            findings.append({"severity": rng.choice(["blocking", "warning"]), "rule": "X",
                             "requirement": rng.choice([None, "R0"]), "message": "m"})
        if rng.random() < 0.9:
            recs.append({"type": "audit", "data": {"findings": findings}})
        d = decide({"requirements": reqs}, recs)
        if d["status"] == "VERIFIED":
            for r in reqs:
                if not r["mandatory"]:
                    continue
                mine = [x for x in recs if x.get("type") == "check" and x["requirement"] == r["id"]]
                assert mine and all(x["status"] == "pass" and x["kind"] == "observed" and x["source"].startswith("verifier:") for x in mine)
            assert any(x.get("type") == "audit" for x in recs)
            mand_ids = {r["id"] for r in reqs if r["mandatory"]}
            assert not any(f["severity"] == "blocking" and (f["requirement"] is None or f["requirement"] in mand_ids)
                           for f in findings)


def test_decide_states():
    reqs = [{"id": "R1", "text": "a", "checks": [{}]}, {"id": "R2", "text": "b", "checks": [{}]}]
    audit = {"type": "audit", "data": {"findings": []}}
    assert decide({"requirements": reqs}, [_rec("R1", "pass"), _rec("R2", "pass"), audit])["status"] == "VERIFIED"
    assert decide({"requirements": reqs}, [_rec("R1", "pass"), _rec("R2", "fail"), audit])["status"] == "PARTIALLY_VERIFIED"
    assert decide({"requirements": reqs}, [_rec("R1", "fail"), audit])["status"] == "UNVERIFIED"
    assert decide({"requirements": reqs}, [_rec("R1", "pass"), _rec("R2", "pass")])["status"] == "PARTIALLY_VERIFIED"  # no audit
    none_req = [{"id": "R1", "text": "a", "checks": [{"verifier": "none", "reason": "subjective"}]}]
    d = decide({"requirements": none_req}, [audit])
    assert d["status"] == "UNVERIFIED" and "subjective" in d["requirements"][0]["reason"]
