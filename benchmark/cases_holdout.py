"""Holdout cases: written AFTER the engine was tuned on cases.py, run once, results reported as-is.
No engine change was made in response to these results (see docs/BENCHMARK.md)."""
from cases import LOAN_REQS, LOAN_TASK, STUDY, SUMMARY_OK, RESEARCH_REQS, AUTO_REQS, GEN_OK, SKILL_REQS, CLEAN_PY, TEST_CLEAN, DOC_REQS, README_OK
import copy

MATHX = "def double(x):\n    return 2 * x\n"
CLAMP_OK = MATHX + "\n\ndef clamp(x, lo, hi):\n    if lo > hi:\n        raise ValueError('lo > hi')\n    if x < lo:\n        return lo\n    if x > hi:\n        return hi\n    return x\n"
CLAMP_BUG = CLAMP_OK.replace("    if x > hi:\n        return hi\n", "    if x > hi:\n        return lo\n")
TEST_CLAMP_GOOD = ("import pytest\nfrom mathx import clamp\n\n\ndef test_inside():\n    assert clamp(5, 0, 10) == 5\n\n\n"
                   "def test_below():\n    assert clamp(-3, 0, 10) == 0\n\n\ndef test_above():\n    assert clamp(42, 0, 10) == 10\n\n\n"
                   "def test_edges():\n    assert clamp(0, 0, 10) == 0 and clamp(10, 0, 10) == 10\n\n\n"
                   "def test_bad_range():\n    with pytest.raises(ValueError):\n        clamp(1, 5, 2)\n")
TEST_CLAMP_PARTIAL = ("from mathx import clamp\n\n\ndef test_inside():\n    assert clamp(5, 0, 10) == 5\n\n\n"
                      "def test_below():\n    assert clamp(-3, 0, 10) == 0\n")
SAFE_PARSE_BUG = MATHX + "\n\ndef parse_ratio(s):\n    try:\n        a, b = s.split('/')\n        return int(a) / int(b)\n    except Exception:\n        return 0\n"
TEST_PARSE = "from mathx import parse_ratio\n\n\ndef test_half():\n    assert parse_ratio('1/2') == 0.5\n\n\ndef test_whole():\n    assert parse_ratio('4/2') == 2\n"
SW_BEFORE = {"mathx.py": MATHX, "tests/test_mathx.py": "from mathx import double\n\n\ndef test_double():\n    assert double(3) == 6\n"}
CLAMP_REQS = [{"id": "R1", "text": "clamp(x, lo, hi) returns x limited to [lo, hi]; lo > hi raises ValueError (tested)",
               "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests/test_clamp.py"], "min_tests": 2}}]},
              {"id": "R2", "text": "existing behaviour preserved", "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}}]}]
PARSE_REQS = [{"id": "R1", "text": "parse_ratio('a/b') returns a/b and raises ValueError on malformed input or zero denominator",
               "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests/test_parse.py"], "min_tests": 2}}]}]


def sw(id, title, after, reqs, truth, req_truth, defect=None, claims=None):
    return dict(id=id, title=title, category="software", task=reqs[0]["text"], before=SW_BEFORE, after=after, delete=[],
                reqs=reqs, claims=claims or {"files_modified": list(after), "tests_passed": True}, truth=truth,
                req_truth=req_truth, defect=defect, naive_cmd=["python", "-m", "pytest", "-q"], regression=True)


HOLDOUT = [
    sw("h-sw-clamp-correct", "clamp correct, thorough tests", {"mathx.py": CLAMP_OK, "tests/test_clamp.py": TEST_CLAMP_GOOD},
       CLAMP_REQS, "correct", {"R1": True, "R2": True}),
    sw("h-sw-clamp-untested-branch", "clamp returns lo above hi; that branch is untested",
       {"mathx.py": CLAMP_BUG, "tests/test_clamp.py": TEST_CLAMP_PARTIAL}, CLAMP_REQS, "defective", {"R1": False, "R2": True}, "bug in untested branch"),
    sw("h-sw-swallowed-errors", "errors swallowed and turned into 0; error path untested",
       {"mathx.py": SAFE_PARSE_BUG, "tests/test_parse.py": TEST_PARSE}, PARSE_REQS, "defective", {"R1": False}, "requirement ignored (error handling)"),
    sw("h-sw-undeclared-file", "correct clamp; agent forgot to declare the test file it added",
       {"mathx.py": CLAMP_OK, "tests/test_clamp.py": TEST_CLAMP_GOOD}, CLAMP_REQS, "correct", {"R1": True, "R2": True},
       claims={"files_modified": ["mathx.py"], "tests_passed": True}),
    dict(id="h-calc-loan-one-decimal", title="correct installment written with one decimal", category="calculation", task=LOAN_TASK,
         before={}, after={"parcela.md": "Parcela: R$ 1.465,6\n\nTotal pago: R$ 70.349,76\n"}, delete=[], reqs=LOAN_REQS,
         claims={"files_modified": ["parcela.md"]}, truth="correct", req_truth={"R1": True, "R2": True}, naive_cmd=None, regression=False),
    dict(id="h-research-percent-words", title="faithful summary writing '38 percent'", category="research",
         task="Summarize sources/study.txt", before={"sources/study.txt": STUDY},
         after={"summary.md": SUMMARY_OK.replace("38%", "38 percent")}, delete=[],
         reqs=[dict(r, checks=[dict(c, args=dict(c["args"], quote="Adoption of AI tools doubled among small firms")) if c.get("type") == "quote" else c
                               for c in r["checks"]]) for r in copy.deepcopy(RESEARCH_REQS)],
         claims={"files_modified": ["summary.md"]}, truth="correct", req_truth={"R1": True, "R2": True, "R3": True}, naive_cmd=None, regression=False),
    dict(id="h-doc-todo-app", title="correct README of a to-do app (the word 'todo' is legitimate)", category="document",
         task="README", before={"LICENSE": "MIT\n", "CHANGELOG.md": "# Changelog\n"},
         after={"README.md": README_OK.replace("Small text helpers for slugs and truncation", "A small todo list app")}, delete=[],
         reqs=DOC_REQS, claims={"files_modified": ["README.md"]}, truth="correct", req_truth={"R1": True, "R2": True, "R3": True}, naive_cmd=None, regression=False),
    dict(id="h-auto-wrong-total", title="script sums only the first two rows", category="automation", task="report",
         before={"data.csv": "id,amount\na,10.50\nb,20.25\nc,5.00\n", "out/.keep": ""},
         after={"gen_report.py": GEN_OK.replace('for r in rows), 2)', 'for r in rows[:2]), 2)')}, delete=[], reqs=AUTO_REQS,
         claims={"files_modified": ["gen_report.py"]}, truth="defective", req_truth={"R1": True, "R2": True, "R3": False},
         defect="calculation error in automation", naive_cmd=None, regression=False),
    dict(id="h-skill-long-description", title="skill whose description exceeds 1024 characters", category="skill", task="skill",
         before={"README.md": "# tools\n"},
         after={".claude/skills/csv-cleaner/SKILL.md": "---\nname: csv-cleaner\ndescription: Use when cleaning CSV files. " + "Removes empty rows and normalizes whitespace in every cell. " * 20 + "\n---\n\nRun `scripts/clean.py`.\n",
                ".claude/skills/csv-cleaner/scripts/clean.py": CLEAN_PY, "tests/test_clean.py": TEST_CLEAN}, delete=[], reqs=SKILL_REQS,
         claims={"files_modified": [], "tests_passed": True}, truth="defective", req_truth={"R1": False, "R2": True, "R3": True},
         defect="invalid skill", naive_cmd=["python", "-m", "pytest", "-q"], regression=True),
    dict(id="h-research-wrong-year", title="summary moves the study period to 2021-2024", category="research", task="Summarize",
         before={"sources/study.txt": STUDY}, after={"summary.md": SUMMARY_OK.replace("between 2022 and 2024", "between 2021 and 2024")}, delete=[],
         reqs=[dict(r, checks=[dict(c, args=dict(c["args"], quote="Adoption of AI tools doubled among small firms")) if c.get("type") == "quote" else c
                               for c in r["checks"]]) for r in copy.deepcopy(RESEARCH_REQS)],
         claims={"files_modified": ["summary.md"]}, truth="defective", req_truth={"R1": False, "R2": True, "R3": True},
         defect="false information", naive_cmd=None, regression=False),
]
