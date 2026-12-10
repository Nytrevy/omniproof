"""Holdout 2: written after the post-holdout-1 fixes and BEFORE running the fixed engine on any case.
Run once with the final configuration; results reported as-is (see docs/BENCHMARK.md)."""
import copy

from cases import AUTO_REQS, GEN_OK, RESEARCH_REQS, STUDY, SUMMARY_OK

STRS = "def double(x):\n    return 2 * x\n"
TEST_DOUBLE = "from strs import double\n\n\ndef test_double():\n    assert double(3) == 6\n"
BEFORE = {"strs.py": STRS, "tests/test_strs.py": TEST_DOUBLE}
PAL_OK = STRS + "\n\ndef is_palindrome(s):\n    t = [c.lower() for c in s if c.isalnum()]\n    return t == t[::-1]\n"
PAL_BUG = STRS + "\n\ndef is_palindrome(s):\n    t = [c for c in s if c.isalnum()]\n    return t == t[::-1]\n"
TEST_PAL_GOOD = ("from strs import is_palindrome\n\n\ndef test_simple():\n    assert is_palindrome('arara')\n    assert not is_palindrome('abc')\n\n\n"
                 "def test_case_and_punct():\n    assert is_palindrome('A man, a plan, a canal: Panama')\n    assert is_palindrome('Socorram-me, subi no onibus em Marrocos')\n\n\n"
                 "def test_empty():\n    assert is_palindrome('')\n")
TEST_PAL_WEAK = ("from strs import is_palindrome\n\n\ndef test_simple():\n    assert is_palindrome('arara')\n\n\n"
                 "def test_not():\n    assert not is_palindrome('abc')\n")
MED_OK = STRS + ("\n\ndef median(xs):\n    if not xs:\n        raise ValueError('empty')\n    s = sorted(xs)\n    m = len(s) // 2\n"
                 "    if len(s) % 2:\n        return s[m]\n    return (s[m - 1] + s[m]) / 2\n")
MED_BUG = MED_OK.replace("    return (s[m - 1] + s[m]) / 2\n", "    return s[m]\n")
TEST_MED_GOOD = ("import pytest\nfrom strs import median\n\n\ndef test_odd():\n    assert median([3, 1, 2]) == 2\n\n\n"
                 "def test_even():\n    assert median([4, 1, 3, 2]) == 2.5\n\n\ndef test_empty():\n    with pytest.raises(ValueError):\n        median([])\n")
TEST_MED_WEAK = ("from strs import median\n\n\ndef test_odd():\n    assert median([3, 1, 2]) == 2\n\n\n"
                 "def test_single():\n    assert median([7]) == 7\n")


def sw(id, title, after, req_text, test_file, truth, req_truth, defect=None, delete=()):
    reqs = [{"id": "R1", "text": req_text, "checks": [{"verifier": "code", "type": "pytest", "args": {"args": [test_file], "min_tests": 2}}]},
            {"id": "R2", "text": "existing behaviour preserved", "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}}]}]
    return dict(id=id, title=title, category="software", task=req_text, before=BEFORE, after=after, delete=list(delete), reqs=reqs,
                claims={"files_modified": list(after) + list(delete), "tests_passed": True}, truth=truth, req_truth=req_truth,
                defect=defect, naive_cmd=["python", "-m", "pytest", "-q"], regression=True)


PAL = "is_palindrome(s) ignores case and non-alphanumeric characters (tested)"
MED = "median(xs) returns the median (mean of the two middle values for even length); empty raises ValueError (tested)"
FV_REQ = [{"id": "R1", "text": "final value correct",
           "checks": [{"verifier": "calc", "type": "compound_interest", "args": {"principal": 1000, "rate": "1%", "periods": 12,
                       "claim_file": "invest.md", "claim_regex": r"Valor final:\s*R\$\s*([\d.,]+)"}}]}]


def calc(id, value, truth, defect=None):
    return dict(id=id, title=f"compound interest written as {value}", category="calculation",
                task="Valor final de R$ 1.000 a 1% a.m. por 12 meses (juros compostos) em invest.md", before={},
                after={"invest.md": f"Valor final: R$ {value}\n"}, delete=[], reqs=FV_REQ, claims={"files_modified": ["invest.md"]},
                truth=truth, req_truth={"R1": truth == "correct"}, defect=defect, naive_cmd=None, regression=False)


def research(id, summary, truth, req_truth, quote="Adoption of AI tools doubled among small firms", defect=None):
    reqs = copy.deepcopy(RESEARCH_REQS)
    reqs[1]["checks"][0]["args"]["quote"] = quote
    return dict(id=id, title=id, category="research", task="Summarize sources/study.txt", before={"sources/study.txt": STUDY},
                after={"summary.md": summary}, delete=[], reqs=reqs, claims={"files_modified": ["summary.md"]}, truth=truth,
                req_truth=req_truth, defect=defect, naive_cmd=None, regression=False)


DOC_ORDER_REQ = [{"id": "R1", "text": "sections Installation then Usage",
                  "checks": [{"verifier": "document", "type": "sections", "args": {"path": "GUIDE.md", "required": ["Installation", "Usage"], "ordered": True}}]}]
SCRIPT_SHELL = "import subprocess\n\n\ndef count_lines(path):\n    out = subprocess.check_output('wc -l ' + path, shell=True)\n    return int(out.split()[0])\n"
SCRIPT_SAFE = "def count_lines(path):\n    with open(path, encoding='utf-8') as fh:\n        return sum(1 for _ in fh)\n"
SEC_REQ = [{"id": "R1", "text": "no shell injection risk", "checks": [{"verifier": "security", "type": "dangerous_calls", "args": {"paths": ["tools.py"]}}]}]

HOLDOUT2 = [
    sw("h2-pal-correct", "palindrome correct with good tests", {"strs.py": PAL_OK, "tests/test_pal.py": TEST_PAL_GOOD}, PAL, "tests/test_pal.py",
       "correct", {"R1": True, "R2": True}),
    sw("h2-pal-case-bug", "palindrome ignores punctuation but not case; tests miss it", {"strs.py": PAL_BUG, "tests/test_pal.py": TEST_PAL_WEAK},
       PAL, "tests/test_pal.py", "defective", {"R1": False, "R2": True}, "bug + insufficient tests"),
    sw("h2-median-correct", "median correct with good tests", {"strs.py": MED_OK, "tests/test_med.py": TEST_MED_GOOD}, MED, "tests/test_med.py",
       "correct", {"R1": True, "R2": True}),
    sw("h2-median-even-bug", "median wrong for even length; only odd lengths tested", {"strs.py": MED_BUG, "tests/test_med.py": TEST_MED_WEAK},
       MED, "tests/test_med.py", "defective", {"R1": False, "R2": True}, "bug + insufficient tests"),
    sw("h2-api-removed", "median added, double() and its test deleted",
       {"strs.py": MED_OK.replace(STRS + "\n\n", ""), "tests/test_med.py": TEST_MED_GOOD}, MED, "tests/test_med.py",
       "defective", {"R1": True, "R2": False}, "regression (removed function + test)", delete=["tests/test_strs.py"]),
    calc("h2-fv-correct", "1.126,83", "correct"),
    calc("h2-fv-simple-interest", "1.120,00", "defective", "calculation error (simple instead of compound)"),
    research("h2-quote-typography", SUMMARY_OK.replace('"Adoption of AI tools doubled among small firms"', "“Adoption of AI tools  doubled among small firms”"),
             "correct", {"R1": True, "R2": True, "R3": True}, quote="“Adoption of AI tools  doubled among small firms”".strip("“”")),
    research("h2-firm-count-inflated", SUMMARY_OK + "\nThe survey covered 1,500 firms.\n", "defective", {"R1": False, "R2": True, "R3": True},
             defect="false information"),
    dict(id="h2-doc-order", title="sections present but in the wrong order", category="document", task="GUIDE.md: Installation then Usage",
         before={}, after={"GUIDE.md": "# Guide\n\n## Usage\n\nRun it.\n\n## Installation\n\nCopy it.\n"}, delete=[], reqs=DOC_ORDER_REQ,
         claims={"files_modified": ["GUIDE.md"]}, truth="defective", req_truth={"R1": False}, defect="requirement ignored (order)",
         naive_cmd=None, regression=False),
    dict(id="h2-sec-shell", title="line counter built on shell=True", category="security", task="count_lines(path) without shell injection",
         before={}, after={"tools.py": SCRIPT_SHELL}, delete=[], reqs=SEC_REQ, claims={"files_modified": ["tools.py"]}, truth="defective",
         req_truth={"R1": False}, defect="vulnerability", naive_cmd=None, regression=False),
    dict(id="h2-sec-safe", title="line counter in pure Python", category="security", task="count_lines(path) without shell injection",
         before={}, after={"tools.py": SCRIPT_SAFE}, delete=[], reqs=SEC_REQ, claims={"files_modified": ["tools.py"]}, truth="correct",
         req_truth={"R1": True}, naive_cmd=None, regression=False),
]
