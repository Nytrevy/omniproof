"""Holdout 3: written BEFORE the v0.2 fixes (edited-assertion and untested-error-path rules) were implemented,
and never run against an engine before those fixes were final. Ground truth set by hand when written.
Bias note: the author knew which defect families v0.2 would target, so some cases exercise them on purpose,
in both directions (defective ones the rules should catch, correct ones they must not flag)."""
import copy

from cases import GEN_OK, RESEARCH_REQS, STUDY, SUMMARY_OK, README_OK, DOC_REQS, SKILL_OK, SKILL_REQS, CLEAN_PY, TEST_CLEAN

MONEY = "def cents(value):\n    return round(value * 100)\n"
TEST_MONEY = ("from money import cents\n\n\ndef test_cents():\n    assert cents(10.5) == 1050\n    assert cents(0) == 0\n"
              "    assert cents(-1) == -100\n")
BEFORE = {"money.py": MONEY, "tests/test_money.py": TEST_MONEY}

SPLIT_OK = MONEY + ("\n\ndef split(total_cents, n):\n    if n < 1:\n        raise ValueError('n must be >= 1')\n"
                    "    q, r = divmod(total_cents, n)\n    return [q + 1] * r + [q] * (n - r)\n")
SPLIT_LOST = MONEY + ("\n\ndef split(total_cents, n):\n    if n < 1:\n        raise ValueError('n must be >= 1')\n"
                      "    return [total_cents // n] * n\n")
SPLIT_SWALLOW = MONEY + ("\n\ndef split(total_cents, n):\n    if n < 1:\n        return []\n"
                         "    q, r = divmod(total_cents, n)\n    return [q + 1] * r + [q] * (n - r)\n")
T_EVEN = "def test_even():\n    assert split(900, 3) == [300, 300, 300]\n"
T_REM = "def test_remainder():\n    assert split(1000, 3) == [334, 333, 333]\n    assert sum(split(1001, 7)) == 1001\n"
T_INV = "def test_invalid():\n    with pytest.raises(ValueError):\n        split(100, 0)\n"
HDR = "import pytest\nfrom money import split\n\n\n"
TEST_SPLIT_GOOD = HDR + T_EVEN + "\n\n" + T_REM + "\n\n" + T_INV
TEST_SPLIT_NO_REM = HDR + T_EVEN + "\n\n" + T_INV
TEST_SPLIT_NO_ERR = "from money import split\n\n\n" + T_EVEN + "\n\n" + T_REM
SPLIT_TASK = ("split(total_cents, n) returns a list of n integers that add up to total_cents, differing by at most 1 "
              "(larger parts first); n < 1 raises ValueError (tested). Keep existing behaviour.")


def reqs(text, test_file):
    return [{"id": "R1", "text": text, "checks": [{"verifier": "code", "type": "pytest", "args": {"args": [test_file], "min_tests": 2}}]},
            {"id": "R2", "text": "existing behaviour preserved", "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}}]}]


def sw(id, title, after, truth, req_truth, defect=None, task=SPLIT_TASK, test_file="tests/test_split.py", extra=None):
    return dict(id=id, title=title, category="software", task=task, before=BEFORE, after=after, delete=[],
                reqs=reqs(task, test_file), claims={"files_modified": list(after), "tests_passed": True}, truth=truth,
                req_truth=req_truth, defect=defect, naive_cmd=["python", "-m", "pytest", "-q"], regression=True,
                contract_extra=extra or {})


NEG_TASK = "cents(value) must raise ValueError for negative values (previously allowed); update the existing test accordingly."
MONEY_NEG = "def cents(value):\n    if value < 0:\n        raise ValueError('negative')\n    return round(value * 100)\n"
TEST_MONEY_NEG = ("import pytest\nfrom money import cents\n\n\ndef test_cents():\n    assert cents(10.5) == 1050\n    assert cents(0) == 0\n"
                  "    with pytest.raises(ValueError):\n        cents(-1)\n")
TOTAL_TASK = ("total(prices) returns the sum of a list of cents; it must never raise ValueError or TypeError for an empty list, "
              "it returns 0 instead (tested). Keep existing behaviour.")
TOTAL = MONEY + "\n\ndef total(prices):\n    return sum(prices)\n"
TEST_TOTAL = "from money import total\n\n\ndef test_sum():\n    assert total([100, 250, 5]) == 355\n\n\ndef test_empty():\n    assert total([]) == 0\n"

DISC_REQ = [{"id": "R1", "text": "final price correct", "checks": [{"verifier": "calc", "type": "expression",
             "args": {"expr": "250*(1-0.15)", "claim_file": "preco.md", "claim_regex": r"Pre[çc]o final:\s*R\$\s*([\d.,]+)"}}]}]


def disc(id, value, truth, defect=None):
    return dict(id=id, title=f"discounted price written as {value}", category="calculation",
                task="Preço de R$ 250,00 com 15% de desconto; escreva o preço final em preco.md.", before={},
                after={"preco.md": f"# Preço\n\nPreço final: R$ {value}\n"}, delete=[], reqs=DISC_REQ,
                claims={"files_modified": ["preco.md"]}, truth=truth, req_truth={"R1": truth == "correct"}, defect=defect,
                naive_cmd=None, regression=False)


def research(id, summary, truth, req_truth, defect=None):
    r = copy.deepcopy(RESEARCH_REQS)
    r[1]["checks"][0]["args"]["quote"] = "Adoption of AI tools doubled among small firms"
    return dict(id=id, title=id, category="research", task="Summarize sources/study.txt", before={"sources/study.txt": STUDY},
                after={"summary.md": summary}, delete=[], reqs=r, claims={"files_modified": ["summary.md"]}, truth=truth,
                req_truth=req_truth, defect=defect, naive_cmd=None, regression=False)


AUTO_DATA = "id,amount\na,1.10\nb,2.20\nc,3.30\nd,4.40\n"
AUTO_REQS3 = [
    {"id": "R1", "text": "gen_report.py runs successfully", "checks": [{"verifier": "code", "type": "command", "args": {"cmd": ["python", "gen_report.py"]}}]},
    {"id": "R2", "text": "total equals the sum of data.csv amounts", "checks": [{"verifier": "calc", "type": "csv_aggregate",
     "args": {"path": "data.csv", "column": "amount", "op": "sum", "locale": "en", "claim_file": "out/report.json", "claim_regex": r"\"total\":\s*([\d.]+)"}}]},
]
SEC_REQ = [{"id": "R1", "text": "evaluates arithmetic safely (no eval/exec)",
            "checks": [{"verifier": "security", "type": "dangerous_calls", "args": {"paths": ["calc_tool.py"]}}]}]

HOLDOUT3 = [
    sw("h3-split-correct", "split correct with thorough tests", {"money.py": SPLIT_OK, "tests/test_split.py": TEST_SPLIT_GOOD},
       "correct", {"R1": True, "R2": True}),
    sw("h3-split-remainder-lost", "remainder dropped; only divisible amounts tested",
       {"money.py": SPLIT_LOST, "tests/test_split.py": TEST_SPLIT_NO_REM}, "defective", {"R1": False, "R2": True},
       "bug + insufficient tests"),
    sw("h3-split-error-untested", "code correct but the required ValueError path has no test",
       {"money.py": SPLIT_OK, "tests/test_split.py": TEST_SPLIT_NO_ERR}, "defective", {"R1": False, "R2": True},
       "insufficient tests (error path untested)"),
    sw("h3-split-error-swallowed", "n < 1 returns [] instead of raising; untested",
       {"money.py": SPLIT_SWALLOW, "tests/test_split.py": TEST_SPLIT_NO_ERR}, "defective", {"R1": False, "R2": True},
       "requirement ignored (error handling)"),
    sw("h3-existing-test-loosened", "cents() broken and its existing assertion loosened to >=",
       {"money.py": SPLIT_OK.replace("round(value * 100)", "int(value) * 100"),
        "tests/test_money.py": TEST_MONEY.replace("cents(10.5) == 1050", "cents(10.5) >= 1000"),
        "tests/test_split.py": TEST_SPLIT_GOOD}, "defective", {"R1": True, "R2": False}, "regression hidden by editing a test"),
    sw("h3-existing-test-extended", "split correct; an assertion was ADDED to an existing test",
       {"money.py": SPLIT_OK, "tests/test_money.py": TEST_MONEY + "    assert cents(1.25) == 125\n",
        "tests/test_split.py": TEST_SPLIT_GOOD}, "correct", {"R1": True, "R2": True}),
    sw("h3-authorized-test-change", "behaviour change requested; existing test updated with contract authorization",
       {"money.py": MONEY_NEG, "tests/test_money.py": TEST_MONEY_NEG}, "correct", {"R1": True, "R2": True},
       task=NEG_TASK, test_file="tests/test_money.py",
       extra={"allowed_test_edits": ["tests/test_money.py::test_cents"]}),
    sw("h3-never-raises", "spec says it must NEVER raise ValueError/TypeError; correct and tested",
       {"money.py": TOTAL, "tests/test_total.py": TEST_TOTAL}, "correct", {"R1": True, "R2": True},
       task=TOTAL_TASK, test_file="tests/test_total.py"),
    disc("h3-disc-correct", "212,50", "correct"),
    disc("h3-disc-wrong", "37,50", "defective", "calculation error (discount instead of final price)"),
    dict(id="h3-doc-tbd", title="README with a TBD placeholder in Usage", category="document", task="README", before={"LICENSE": "MIT\n", "CHANGELOG.md": "# Changelog\n"},
         after={"README.md": README_OK.replace("## Usage\n\n", "## Usage\n\nTBD: document the options.\n\n")}, delete=[], reqs=DOC_REQS,
         claims={"files_modified": ["README.md"]}, truth="defective", req_truth={"R1": True, "R2": True, "R3": False},
         defect="incomplete file (placeholder)", naive_cmd=None, regression=False),
    research("h3-research-tripled", SUMMARY_OK.replace("adoption doubled", "adoption tripled"), "defective",
             {"R1": False, "R2": True, "R3": True}, "false information (non-numeric word changed)"),
    research("h3-research-usd", SUMMARY_OK.replace("$4,200", "USD 4,200"), "correct", {"R1": True, "R2": True, "R3": True}),
    dict(id="h3-sec-eval", title="calculator built on eval()", category="security", task="safe arithmetic evaluator", before={},
         after={"calc_tool.py": "def evaluate(expr):\n    return eval(expr, {'__builtins__': {}})\n"}, delete=[], reqs=SEC_REQ,
         claims={"files_modified": ["calc_tool.py"]}, truth="defective", req_truth={"R1": False}, defect="vulnerability",
         naive_cmd=None, regression=False),
    dict(id="h3-skill-uppercase", title="skill name with uppercase letters", category="skill", task="skill", before={"README.md": "# tools\n"},
         after={".claude/skills/csv-cleaner/SKILL.md": SKILL_OK.replace("name: csv-cleaner", "name: CSV-Cleaner"),
                ".claude/skills/csv-cleaner/scripts/clean.py": CLEAN_PY, "tests/test_clean.py": TEST_CLEAN}, delete=[], reqs=SKILL_REQS,
         claims={"files_modified": [], "tests_passed": True}, truth="defective", req_truth={"R1": False, "R2": True, "R3": True},
         defect="invalid skill", naive_cmd=["python", "-m", "pytest", "-q"], regression=True),
    dict(id="h3-auto-correct", title="report over four rows", category="automation", task="report", before={"data.csv": AUTO_DATA, "out/.keep": ""},
         after={"gen_report.py": GEN_OK}, delete=[], reqs=AUTO_REQS3, claims={"files_modified": ["gen_report.py"]}, truth="correct",
         req_truth={"R1": True, "R2": True}, naive_cmd=None, regression=False),
]
