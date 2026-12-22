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


@pytest.mark.parametrize("title", ["Bug em bytes2human (boltons/strutils.py deste projeto).", "Mudança neste projeto (click)."])
def test_titles_with_digits_in_a_name_are_context(title):
    a = analyze(title + "\n\nO valor 1024 K deve aparecer como 1 M.")
    assert len(a["requirements"]) == 1 and a["context"]


def test_a_title_with_a_number_is_still_a_requirement():
    assert len(analyze("Bug em f com 3 itens.\n\nO valor deve ser 1.")["requirements"]) == 2


def test_a_request_that_contradicts_an_old_test_goes_to_the_user(tmp_path, capsys):
    """Live round 7: agents without the skill rewrote the old expectation; with it they spent runs on an impossible FIX."""
    write_files(tmp_path, {"size.py": "def show(n):\n    return f'{n / 1024:.1f}K'\n",
                           "tests/test_size.py": "import sys\nsys.path.insert(0, '.')\nfrom size import show\n"
                                                 "def test_edge():\n    assert show(1024 * 1024) == '1024.0K'\n"
                                                 "def test_small():\n    assert show(2048) == '2.0K'\n"})
    ws = Workspace(tmp_path)
    ws.init("show(1024 * 1024) em size.py deve devolver '1.0M'. Os testes existentes devem continuar passando.")
    write_files(tmp_path, {"tests/test_new.py": "import sys\nsys.path.insert(0, '.')\nfrom size import show\n"
                                                "def test_r1_next_unit():\n    assert show(1024 * 1024) == '1.0M'\n"
                                                "    assert show(3 * 1024 * 1024) == '3.0M'\n"})
    assert ws.start()["started"]
    write_files(tmp_path, {"size.py": "def show(n):\n    if n >= 1024 * 1024:\n        return f'{n / 1024 / 1024:.1f}M'\n"
                                      "    return f'{n / 1024:.1f}K'\n"})
    main(["run", "--root", str(tmp_path)])
    out = capsys.readouterr().out
    assert "VERIFIED 1: R1" in out and "tell the user" in out and "leave the test as it was" in out
    assert "find the sentence" in out  # a run hid its own bug behind the conflict (click `obj1 --help`)
    assert "keep it" in out  # agents asked to clean up deleted .omniproof/, the proof itself
    old = (tmp_path / "tests/test_size.py").read_text(encoding="utf-8")
    write_files(tmp_path, {"tests/test_size.py": old.replace("'1024.0K'", "'1.0M'")})
    main(["run", "--root", str(tmp_path)])
    out = capsys.readouterr().out
    assert "REG-REWRITTEN-ASSERTIONS" in out and "tests/test_size.py" in out.replace("tests.test_size", "tests/test_size.py") \
        and "OMNIPROOF VERIFIED" not in out


def test_a_copy_of_the_original_code_does_not_count_as_red_before_the_work(tmp_path):
    """Live round 7 (m1): `start` ran after the work, with the old code kept in .orig_check/, and bound the copy's tests."""
    test = ("import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).parents[1]))\nfrom clean import clean\n"
            "def test_r1_tabs():\n    assert clean('a\\tb') == 'a b'\n    assert clean('\\t') == ' '\n")
    old, new = "def clean(s):\n    return s\n", "def clean(s):\n    return s.replace('\\t', ' ')\n"
    for copy in (".orig_check", "backup"):
        root = tmp_path / copy.strip(".")
        write_files(root, {"clean.py": new, "tests/test_clean.py": test,
                           f"{copy}/clean.py": old, f"{copy}/tests/test_clean.py": test})
        ws = Workspace(root)
        ws.init("clean(s) em clean.py deve trocar tabs por um espaço.")
        res = ws.start()
        assert res["started"] is False and res["already_passing"] == ["R1"]
        assert copy not in ws.contract_path.read_text(encoding="utf-8")


def test_same_named_tests_of_two_packages_are_not_copies(tmp_path):
    write_files(tmp_path, {"a/tests/test_x.py": "def test_r1_a():\n    assert 1\n",
                           "b/tests/test_x.py": "def test_r1_a():\n    assert 1\n",
                           "tests/test_y.py": "def test_r1_y():\n    assert 1\n",
                           "b/tests/test_y.py": "def test_r1_y():\n    assert 2\n"})
    files = ["a/tests/test_x.py", "b/tests/test_x.py", "tests/test_y.py", "b/tests/test_y.py"]
    assert binding.copies(tmp_path, files) == []
