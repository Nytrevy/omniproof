"""A requirement that promises a whole external standard cannot be proven by examples the agent wrote from memory."""
import pytest

from conftest import write_files
from omniproof import quality, standards
from omniproof.engine import Workspace

TASK = "Crie minitoml.py. Precisa seguir a especificação TOML 1.0.0 inteira."


@pytest.mark.parametrize("text, task, expected", [
    ("Precisa seguir a especificação TOML 1.0.0 inteira: todo documento válido tem que ser lido", "", "TOML"),
    ("Implement the full RFC 8259 grammar", "", "RFC 8259"),
    ("The site must be fully WCAG 2.2 compliant", "", "WCAG"),
    ("O resultado tem que ser igual ao da especificação para qualquer documento",
     "Um conversor que segue a especificação CommonMark 0.31 inteira.", "CommonMark"),
    # a standard named for a detail, or a total word about something else
    ("Every row has the date in ISO 8601 format", "", ""),
    ("Corrija todos os bugs do leitor de YAML", "", ""),
    ("The CLI reads a TOML config file", "", ""),
    ("Fix all lint errors in PEP 8 style", "", ""),
    ("Todos os títulos seguem o padrão do manual", "Relatório com datas em ISO 8601.", ""),
    ("Devolve HTML no formato dos exemplos da especificação (links aceitam qualquer endereço)",
     "Segue a especificação CommonMark 0.31 inteira.", ""),
])
def test_what_counts_as_promising_a_whole_standard(text, task, expected):
    assert standards.promised({"text": text}, task) == expected


def _project(tmp_path, reference=None, use_it=False):
    write_files(tmp_path, {"suite/cases.txt": "a=1\n"})
    req = {"id": "R1", "text": "Precisa seguir a especificação TOML 1.0.0 inteira", "mandatory": True, "checks": []}
    if reference:
        req["reference"] = reference
    import json
    write_files(tmp_path, {
        ".omniproof/contract.json": json.dumps({"schema": "omniproof/contract@1", "task": TASK, "category": "software",
                                                "requirements": [req]}),
        "tests/test_toml.py": ("import sys, pathlib\nsys.path.insert(0, '.')\n"
                               + ("CASES = pathlib.Path('suite/cases.txt').read_text()\n" if use_it else "CASES = 'a=1'\n")
                               + "def test_r1_reads():\n    import minitoml\n    assert minitoml.loads(CASES.strip()) == {'a': 1}\n"
                                 "    assert minitoml.loads('b=2') == {'b': 2}\n")})
    e = Workspace(tmp_path)
    started = e.start()
    assert started["started"], started
    write_files(tmp_path, {"minitoml.py": "def loads(s):\n    k, v = s.split('=')\n    return {k: int(v)}\n"})
    return started, e.run()


def test_own_examples_do_not_prove_a_whole_standard(tmp_path):
    started, rep = _project(tmp_path)
    assert "Q-NO-REFERENCE" in [f["rule"] for f in started["review"]["findings"]]
    assert rep["status"] != "VERIFIED" and rep["next_action"]["action"] == "ESCALATE", rep["next_action"]
    assert "AUD-NO-REFERENCE" in rep["next_action"]["why"]


def test_a_reference_that_existed_before_and_is_read_by_the_tests_is_enough(tmp_path):
    started, rep = _project(tmp_path, "suite/cases.txt", use_it=True)
    assert "Q-NO-REFERENCE" not in [f["rule"] for f in started["review"]["findings"]]
    assert rep["status"] == "VERIFIED", rep["audit_findings"]


@pytest.mark.parametrize("reference, use_it, why", [("suite/cases.txt", False, "no test"), ("suite/none.txt", True, "did not exist")])
def test_a_reference_nobody_reads_or_that_never_existed_does_not_count(tmp_path, reference, use_it, why):
    _started, rep = _project(tmp_path, reference, use_it)
    assert rep["status"] != "VERIFIED"
    assert why in next(f["message"] for f in rep["audit_findings"] if f["rule"] == "AUD-NO-REFERENCE")


def test_the_rest_is_fixed_before_asking_for_the_reference():
    from omniproof.report import next_action
    nr = {"severity": "blocking", "rule": "AUD-NO-REFERENCE", "requirement": "R1", "message": "x"}
    na = next_action("UNVERIFIED", [nr], [{"id": "R1", "status": "UNVERIFIED"}, {"id": "R2", "status": "FAILED"}], 1, 5)
    assert na["action"] == "FIX" and na["items"] == ["R2 FAILED"]
    assert next_action("UNVERIFIED", [nr], [{"id": "R1", "status": "UNVERIFIED"}], 1, 5)["action"] == "ESCALATE"
