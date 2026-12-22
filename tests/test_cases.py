"""Every case the request names one by one needs its own test (cases.py). In a live run the third of three named cases was
never tested, was still broken, and the report said VERIFIED."""
import json

import pytest

from conftest import write_files
from omniproof import binding, cases
from omniproof.cli import main
from omniproof.engine import Workspace
from omniproof.requirements import analyze


@pytest.mark.parametrize("text, expected", [
    ("Há outros com o mesmo problema: no lexer e nos filtros do format(), por exemplo com delimitadores e aspas que abrem e "
     "nunca fecham, e com listas longas de tuplas usando reindent=True",
     ["delimitadores", "aspas que abrem e nunca fecham", "listas longas de tuplas usando reindent=True"]),
    ("Fix every slow path, for example unclosed quotes and delimiters that never close, and long tuple lists.",
     ["unclosed quotes", "delimiters that never close", "long tuple lists"]),
    ("Corrija para todas as construções que podem aparecer: IF, CASE (tanto a expressão CASE ... END quanto o comando), FOR e WHILE",
     ["IF", "CASE", "FOR", "WHILE"]),
    ("Corrija os outros, inclusive em listas, imagens, links (inclusive vazios, `[r]: <>`) e tabelas (plugin table)",
     ["listas", "imagens", "links", "tabelas"]),
    ("Reject bad input, such as empty strings, negative numbers or NaN.", ["empty strings", "negative numbers", "NaN"]),
    # not lists of cases
    ("Use a tool such as ruff or black.", []),
    ("O total deve incluir frete, por exemplo.", []),
    ("Handles any date format, e.g. 2024-01-02", []),
    ('Todos os valores: f("a") deve dar 1, f("b") deve dar 2', []),
    ("Não pode quebrar nada, inclusive no Windows.", []),
    ("The function takes a price, a quantity and a discount", []),
])
def test_extract(text, expected):
    assert cases.extract(text) == expected


def test_letters_in_test_names():
    tagged = {"R3": ["tests/t.py::test_r3b_quotes", "tests/t.py::TestR3::test_r3ac_both"], "R4": ["tests/t.py::test_r4_x"]}
    assert {k: sorted(v) for k, v in binding.letters(tagged).items()} == {"R3": ["a", "b", "c"]}
    assert binding._tags("test_r3b_r4_x") == {"R3", "R4"} and binding._tags("test_r3_x") == {"R3"}


REQUEST = ("A função clean(s) em limpa.py deve remover todo tipo de separador, por exemplo tabulações, quebras de linha e "
           "espaços duplicados.")
BODY = ("import sys\nsys.path.insert(0, '.')\nfrom limpa import clean\n"
        "def test_r1a_tabs():\n    assert clean('a\\tb') == 'a b'\n"
        "def test_r1b_newlines():\n    assert clean('a\\nb') == 'a b'\n")
THIRD = "def test_r1c_double_spaces():\n    assert clean('a  b') == 'a b'\n"
OLD = "def clean(s):\n    return s\n"


def _start(root, body):
    write_files(root, {"limpa.py": OLD, "tests/test_limpa.py": body})
    ws = Workspace(root)
    if not ws.contract_path.exists():
        ws.init(REQUEST)
    return ws, ws.start()


def test_start_refuses_a_named_case_without_a_test(tmp_path):
    assert analyze(REQUEST)["requirements"][0]["cases"] == ["tabulações", "quebras de linha", "espaços duplicados"]
    ws, res = _start(tmp_path, BODY)
    msg = next(f["message"] for f in res["review"]["findings"] if f["rule"] == "Q-CASE-UNTESTED")
    assert not res["started"] and "c) espaços duplicados" in msg and "test_r1c_" in msg and "tabulações" not in msg
    ws, res = _start(tmp_path, BODY + THIRD)
    assert res["started"], res
    # the code that fixes only two of the three cases cannot be VERIFIED
    write_files(tmp_path, {"limpa.py": "def clean(s):\n    return s.replace('\\t', ' ').replace('\\n', ' ')\n"})
    assert ws.run()["status"] != "VERIFIED"
    write_files(tmp_path, {"limpa.py": "def clean(s):\n    return ' '.join(s.split())\n"})
    rep = ws.run()
    assert rep["status"] == "VERIFIED", rep["audit_findings"]


def test_dropping_or_only_claiming_a_case_is_shown_to_the_user(tmp_path):
    write_files(tmp_path, {"limpa.py": OLD, "tests/test_limpa.py": BODY})
    ws = Workspace(tmp_path)
    ws.init(REQUEST)
    c = json.loads(ws.contract_path.read_text(encoding="utf-8"))
    c["requirements"][0]["cases"] = ["tabulações", "outra coisa"]
    c["requirements"][0]["cases_covered"] = {"b": "checked in another repository"}
    write_files(tmp_path, {".omniproof/contract.json": json.dumps(c)})
    assert ws.start()["started"]
    write_files(tmp_path, {"limpa.py": "def clean(s):\n    return ' '.join(s.split())\n"})
    rules = {f["rule"]: f["message"] for f in ws.run()["audit_findings"]}
    assert "espaços duplicados" in rules["AUD-CASE-DROPPED"] and "another repository" in rules["AUD-CASE-CLAIMED"]


def test_a_new_test_that_already_passes_is_pointed_out(tmp_path, capsys):
    weak = BODY + THIRD.replace("'a  b'", "'a b'")  # the input has no double space: it cannot see the bug
    write_files(tmp_path, {"limpa.py": OLD, "tests/test_limpa.py": weak})
    assert main(["init", REQUEST, "--root", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "case r1c: espaços duplicados" in out and "test_r3b_*" in out
    main(["start", "--root", str(tmp_path)])
    out = capsys.readouterr().out
    line = next(x for x in out.splitlines() if "already pass before the work" in x)
    assert "test_r1c_double_spaces" in line and "test_r1a_tabs" not in line


@pytest.mark.parametrize("reason, ok", [
    ("user-approved: user said secrets scan not needed", True),
    ("user-approved: 'pode baixar o mínimo para 3 itens'", True),
    ("user-approved: AUTORIZO TUDO EXCETO POSTAR NO GITHUB (r4 size 4000 exceeds)", False),
    ("user-approved: go ahead", False), ("user-approved:", False), ("changed the size", False),
])
def test_a_general_authorization_is_not_approval_of_new_criteria(reason, ok):
    from omniproof.auditor import approved
    assert approved(reason) is ok


def test_creating_a_code_file_is_software():
    text = "Crie o arquivo minimark.py com um conversor de Markdown que segue a especificação do documento, extrair resumo"
    assert analyze(text)["category"] == "software"


def test_how_the_news_arrived_is_context_not_a_requirement():
    a = analyze("Recebemos um alerta de segurança: o app.py deste projeto (um conversor) gasta CPU demais com texto malicioso. "
                "O tempo de parse() deve crescer de forma linear.\n\nAlguns exemplos que me mandaram:\n- texto com 2000 aspas trava;\n")
    texts = [r["text"] for r in a["requirements"]]
    assert len(texts) == 2 and texts[0].startswith("O tempo") and "aspas" in texts[1]
    assert any(c.startswith("Recebemos") for c in a["context"]) and any("exemplos" in c for c in a["context"])
    # a report that carries the instruction is kept
    assert "deve" in analyze("Recebemos um pedido: a função f(x) deve devolver 3.")["requirements"][0]["text"]
