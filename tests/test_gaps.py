"""Closing known gaps: new mutation operators, acceptance examples from the request, JUnit from any test runner."""
from __future__ import annotations

import json
import os
import time

import pytest

from conftest import write_files
from omniproof import junit, regression
from omniproof.config import DEFAULTS, load_config, validate_config
from omniproof.contract import validate
from omniproof.mutation import choose, mutate, sites
from omniproof.requirements import analyze, extract_examples
from omniproof.security import SafeRunner
from omniproof.verifiers import check_type_map, registry
from omniproof.verifiers.code import CodeVerifier


def kinds(src):
    return [(k, d) for k, _line, d in sites(src)]


# ================================================================== mutation operators
def test_call_removal_of_normalisers():
    src = "def f(s):\n    return s.strip().lower()\n"
    assert ("call", "remove .strip()") in kinds(src) and ("call", "remove .lower()") in kinds(src)
    i = [k for k, _ in kinds(src)].index("call")
    assert "s.lower()" in mutate(src, i)[0] and ".strip()" not in mutate(src, i)[0]


@pytest.mark.parametrize("src", [
    "def f(s):\n    return s.strip('x')\n",        # has arguments: not a pure normaliser call
    "def f(s):\n    return s.split()\n",           # not in the normaliser list
    "X = 'A'.lower()\n",                           # module level
    "if __name__ == '__main__':\n    print('a'.upper())\n",
])
def test_call_removal_skips(src):
    assert not [k for k, _ in kinds(src) if k == "call"]


def test_slice_bounds_shift_including_negative_and_no_duplicates():
    src = "def f(s):\n    return s[1:-1]\n"
    ks = kinds(src)
    assert ks.count(("slice", "slice lower 1 -> 2")) == 1 and ("slice", "slice upper -1 -> -2") in ks
    assert not [k for k, _ in ks if k == "const"]  # bounds are not also mutated as plain constants
    assert mutate(src, 0)[0].strip().endswith("s[2:-1]") and mutate(src, 1)[0].strip().endswith("s[1:-2]")


def test_slice_with_variable_bounds_is_not_shifted():
    assert not [k for k, _ in kinds("def f(s, n):\n    return s[:n]\n") if k == "slice"]
    assert not [k for k, _ in kinds("S = 'abc'[1:]\n") if k == "slice"]


def test_string_constants_inside_functions():
    src = "def f(parts):\n    return '-'.join(parts)\n"
    assert ("str", "'-' -> ''") in kinds(src)
    i = [k for k, _ in kinds(src)].index("str")
    assert "''.join(parts)" in mutate(src, i)[0]


@pytest.mark.parametrize("src", [
    'def f():\n    """Docstring."""\n    return 1\n',
    "def f(x):\n    raise ValueError('bad input')\n",
    "def f(x):\n    assert x, 'x is required'\n",
    "import logging\ndef f(x):\n    logging.info('hello')\n    print('hi')\n",
    "def f(x):\n    return f'{x}!'\n",
    "def f(x):\n    return '{} items'.format(x)\n",
    "def f(x):\n    return 'value: %s' % x\n",
    "def f(d):\n    return d['key']\n",
    "def f():\n    return {'key': 1}\n",
    "MODE = 'fast'\n",
])
def test_string_mutation_skips_messages_formats_and_keys(src):
    assert not [k for k, _ in kinds(src) if k == "str"]


def test_budget_is_respected_and_logic_comes_first():
    src = "def f(s):\n" + "".join(f"    s = s.lower()[1:] + '{c}'\n" for c in "abcdefghij") + "    return s\n"
    all_sites = sites(src)
    assert len(all_sites) > 30
    for limit in (0, 1, 6):
        picked = choose(all_sites, limit)
        assert len(picked) == limit
    assert all(all_sites[i][0] != "str" for i in choose(all_sites, 6))  # strings only fill a leftover budget


def _mutation_project(tmp_path, tests):
    write_files(tmp_path, {
        "strs.py": "def is_palindrome(t):\n    t = t.lower()\n    return t == t[::-1]\n",
        "tests/test_strs.py": "from strs import is_palindrome\n\n" + tests})


def test_call_removal_is_killed_only_by_tests_that_use_upper_case(ctx, tmp_path):
    weak = "def test_pal():\n    assert is_palindrome('aba')\n    assert not is_palindrome('abc')\n"
    _mutation_project(tmp_path, weak)
    r = CodeVerifier().run("mutation", {"source": "strs.py", "cmd": ["python", "-m", "pytest", "tests"]}, ctx)
    assert any("remove .lower()" in s["mutation"] for s in r.data["survivors"])
    strong = weak + "\ndef test_case():\n    assert is_palindrome('Aba')\n"
    _mutation_project(tmp_path, strong)
    r = CodeVerifier().run("mutation", {"source": "strs.py", "cmd": ["python", "-m", "pytest", "tests"]}, ctx)
    assert not any("remove .lower()" in s["mutation"] for s in r.data["survivors"])


# ================================================================== acceptance examples from the request
@pytest.mark.parametrize("text,expected", [
    ('is_palindrome("Aba") -> True', [("is_palindrome", ["Aba"], {}, "expect", True)]),
    ("double(10) == 20 and double(-1.5) == -3.0",
     [("double", [10], {}, "expect", 20), ("double", [-1.5], {}, "expect", -3.0)]),
    ('parse("") raises ValueError', [("parse", [""], {}, "raises", "ValueError")]),
    ("soma(2, 3) deve retornar 5; soma(a=1, b=1) retorna 2",
     [("soma", [2, 3], {}, "expect", 5), ("soma", [], {"a": 1, "b": 1}, "expect", 2)]),
    ("flag(0) -> false; find([]) => null", [("flag", [0], {}, "expect", False), ("find", [[]], {}, "expect", None)]),
    ("pair(1) -> (1, 2)", [("pair", [1], {}, "expect", [1, 2])]),
    ('split_words("a, b") -> ["a", "b"].', [("split_words", ["a, b"], {}, "expect", ["a", "b"])]),
    ('slug("Olá Mundo") → "ola-mundo"', [("slug", ["Olá Mundo"], {}, "expect", "ola-mundo")]),
    ("lib.norm(' x ') returns 'x'", [("lib.norm", [" x "], {}, "expect", "x")]),
    ('to_int("x") lança ValueError', [("to_int", ["x"], {}, "raises", "ValueError")]),
])
def test_extract_examples(text, expected):
    got = [(e["function"], e["args"], e.get("kwargs", {}), "raises" if "raises" in e else "expect",
            e.get("raises", e.get("expect"))) for e in extract_examples(text)]
    assert got == expected


@pytest.mark.parametrize("text", [
    "len(x) == 3", "print('a') -> nothing", "f(x) -> 1", "g(1) is fast", "h(1, -> 2", "k({1, 2}) -> 3",
    "Implement double(n) carefully", "call(open('f')) -> 1", "",
])
def test_extract_examples_ignores_non_examples(text):
    assert extract_examples(text) == []


def test_init_draft_gets_runnable_examples_check(tmp_path):
    a = analyze('Fix is_palindrome in strs.py so it ignores case: is_palindrome("Aba") -> True, is_palindrome("ab") -> False.')
    checks = a["contract_draft"]["requirements"][0]["checks"]
    assert checks == [{"verifier": "code", "type": "examples", "args": {
        "path": "strs.py", "function": "is_palindrome",
        "cases": [{"args": ["Aba"], "expect": True}, {"args": ["ab"], "expect": False}]}, "drafted_by": "init"}]
    reg = registry(load_config(tmp_path), tmp_path)
    assert not validate(a["contract_draft"], set(reg), check_type_map(reg))["errors"]
    # the drafted check really runs against an implementation
    from conftest import contract  # noqa: F401  (fixture module)
    from omniproof.security import SafeRunner as _R
    from omniproof.verifiers.base import VerifyContext
    write_files(tmp_path, {"strs.py": "def is_palindrome(t):\n    t = t.lower()\n    return t == t[::-1]\n"})
    cfg = load_config(tmp_path)
    r = CodeVerifier().run("examples", checks[0]["args"], VerifyContext(tmp_path, _R(tmp_path, cfg), cfg))
    assert r.status == "pass"


def test_examples_without_known_file_stay_suggestions_with_a_question():
    a = analyze("Implement double(n): double(10) == 20.")
    req = a["requirements"][0]
    assert not req["checks"]
    assert req["suggested_checks"][-1]["args"]["path"] == "<module.py>"
    assert any("double" in q["question"] for q in a["ambiguities"])


def test_examples_go_to_the_requirement_that_mentions_them():
    a = analyze('- Add slugify to text.py: slugify("A B") -> "a-b"\n- Add clamp to num.py: clamp(5, 0, 3) -> 3')
    r1, r2 = a["contract_draft"]["requirements"]
    assert r1["checks"][0]["args"]["path"] == "text.py" and r1["checks"][0]["args"]["function"] == "slugify"
    assert r2["checks"][0]["args"]["path"] == "num.py" and r2["checks"][0]["args"]["cases"] == [{"args": [5, 0, 3], "expect": 3}]


def test_requests_without_examples_are_unchanged():
    a = analyze("Write a README with installation steps.")
    assert a["examples"] == [] and all(not r["checks"] for r in a["contract_draft"]["requirements"])


# ================================================================== JUnit from any runner
def _xml(tmp_path, name, body):
    p = tmp_path / name
    p.write_text(body, encoding="utf-8")
    return p


JEST = """<?xml version="1.0" encoding="UTF-8"?>
<testsuites name="jest tests" tests="3" failures="1">
  <testsuite name="sum.test.js" tests="3">
    <testcase classname="sum adds" name="sum adds" time="0.01"/>
    <testcase classname="sum negative" name="sum negative" time="0.01"><failure>Expected 0</failure></testcase>
    <testcase classname="sum todo" name="sum todo"><skipped/></testcase>
  </testsuite>
</testsuites>"""

GO = """<testsuites>
  <testsuite name="example.com/calc" tests="2" failures="1">
    <testcase classname="example.com/calc" name="TestAdd" time="0.00"/>
    <testcase classname="example.com/calc" name="TestDiv" time="0.00"><failure message="Failed">div by zero</failure></testcase>
  </testsuite>
</testsuites>"""

NEXTEST = """<testsuites name="nextest-run" tests="2" failures="0">
  <testsuite name="calc" tests="2">
    <testcase name="tests::flaky" classname="calc"><flakyFailure message="first try failed"/></testcase>
    <testcase name="tests::stable" classname="calc"/>
  </testsuite>
</testsuites>"""


def test_parses_jest_go_and_nextest_reports(tmp_path):
    j = junit.parse(_xml(tmp_path, "jest.xml", JEST))
    assert j["cases"] == {"sum adds::sum adds": "passed", "sum negative::sum negative": "failed",
                          "sum todo::sum todo": "skipped"}
    g = junit.parse(_xml(tmp_path, "go.xml", GO))
    assert g["cases"]["example.com/calc::TestDiv"] == "failed" and g["counts"]["passed"] == 1
    n = junit.parse(_xml(tmp_path, "nextest.xml", NEXTEST))
    assert n["cases"] == {"calc::tests::flaky": "passed", "calc::tests::stable": "passed"}  # a retried pass is a pass


def test_status_attributes_namespaces_and_classless_cases(tmp_path):
    body = ('<ns:testsuites xmlns:ns="urn:x"><ns:testsuite name="Suite">'
            '<ns:testcase name="a" status="skipped"/><ns:testcase name="b" result="failed"/>'
            '<ns:testcase name="c"/></ns:testsuite></ns:testsuites>')
    p = junit.parse(_xml(tmp_path, "x.xml", body))
    assert p["cases"] == {"Suite::a": "skipped", "Suite::b": "failed", "Suite::c": "passed"}


def test_several_files_merge_and_worst_outcome_wins(tmp_path):
    a = _xml(tmp_path, "a.xml", '<testsuite name="s"><testcase classname="m" name="t"/></testsuite>')
    b = _xml(tmp_path, "b.xml", '<testsuite name="s"><testcase classname="m" name="t"><error/></testcase>'
                                '<testcase classname="m" name="u"/></testsuite>')
    p = junit.parse_many([a, b])
    assert p["cases"] == {"m::t": "error", "m::u": "passed"} and p["counts"]["tests"] == 3


@pytest.mark.parametrize("body,msg", [
    ("<testsuite><testcase", "invalid JUnit XML"),
    ("", "invalid JUnit XML"),
    ("<html><body/></html>", "not a JUnit report"),
    ('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><testsuite/>', "DOCTYPE"),
])
def test_malformed_or_hostile_reports_are_refused(tmp_path, body, msg):
    with pytest.raises(ValueError, match=msg):
        junit.parse(_xml(tmp_path, "bad.xml", body))


def test_too_large_report_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(junit, "MAX_XML_BYTES", 10)
    with pytest.raises(ValueError, match="too large"):
        junit.parse(_xml(tmp_path, "big.xml", GO))


# a stand-in for jest/go/cargo: writes a JUnit report where it is told to, then exits like a test runner
FAKE_RUNNER = """import os, sys
out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else os.environ.get("REPORT")
fail = os.path.exists("FAIL")
xml = ('<testsuites><testsuite name="calc">'
       '<testcase classname="calc" name="TestAdd"/>'
       + ('<testcase classname="calc" name="TestDiv"><failure/></testcase>' if fail else
          '<testcase classname="calc" name="TestDiv"/>') + '</testsuite></testsuites>')
if out:
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    open(out, "w").write(xml)
sys.exit(1 if fail else 0)
"""


def _cfg(tmp_path, **reg):
    cfg = load_config(tmp_path)
    cfg["regression"].update(reg)
    return validate_config(cfg)


def test_placeholder_in_command_gives_per_test_tracking(tmp_path):
    write_files(tmp_path, {"runner.py": FAKE_RUNNER})
    cfg = _cfg(tmp_path, command=["python", "runner.py", "{junit}"])
    base = regression.run_tests(tmp_path, cfg, SafeRunner(tmp_path, cfg))
    assert base["junit_source"] == "placeholder" and base["cases"]["calc::TestDiv"] == "passed"
    write_files(tmp_path, {"FAIL": "1"})
    cur = regression.run_tests(tmp_path, cfg, SafeRunner(tmp_path, cfg))
    findings = regression.compare({"tests": base}, {"tests": cur}, cfg)["findings"]
    assert any(f["rule"] == "REG-BROKEN-TESTS" and "calc::TestDiv" in f["message"] for f in findings)


def test_placeholder_in_env(tmp_path):
    write_files(tmp_path, {"runner.py": FAKE_RUNNER})
    cfg = _cfg(tmp_path, command=["python", "runner.py", "--ci"], env={"REPORT": "{junit}"})
    res = regression.run_tests(tmp_path, cfg, SafeRunner(tmp_path, cfg))
    assert res["junit_source"] == "placeholder" and res["counts"]["tests"] == 2


def test_configured_report_path_is_read_only_when_fresh(tmp_path):
    write_files(tmp_path, {"runner.py": FAKE_RUNNER})
    stale = tmp_path / "reports" / "old.xml"
    write_files(tmp_path, {"reports/old.xml": '<testsuite><testcase classname="x" name="ghost"/></testsuite>'})
    old = time.time() - 3600
    os.utime(stale, (old, old))
    cfg = _cfg(tmp_path, command=["python", "runner.py", "reports/junit.xml"], junit_xml="reports/*.xml")
    res = regression.run_tests(tmp_path, cfg, SafeRunner(tmp_path, cfg))
    assert res["junit_source"] == "junit_xml" and res["junit_files"] == 1 and "x::ghost" not in res["cases"]


def test_runner_without_report_is_compared_by_exit_code_and_says_so(tmp_path):
    write_files(tmp_path, {"runner.py": FAKE_RUNNER})
    cfg = _cfg(tmp_path, command=["python", "runner.py", "--ci"])
    res = regression.run_tests(tmp_path, cfg, SafeRunner(tmp_path, cfg))
    assert "cases" not in res and "junit_xml" in res["junit_note"] and res["exit_code"] == 0
    cfg = _cfg(tmp_path, command=["python", "runner.py", "--ci"], junit_xml="nowhere/*.xml")
    res = regression.run_tests(tmp_path, cfg, SafeRunner(tmp_path, cfg))
    assert "no JUnit report" in res["junit_error"]


def test_report_paths_outside_the_project_are_ignored(tmp_path):
    assert regression._fresh_reports(tmp_path, ["../*.xml", "/etc/*.xml", "C:/x/*.xml"], 0) == []


@pytest.mark.parametrize("reg,ok", [
    ({"junit_xml": "a.xml"}, True), ({"junit_xml": ["a/*.xml", "b.xml"]}, True), ({"junit_xml": 3}, False),
    ({"junit_xml": []}, False), ({"env": {"JEST_JUNIT_OUTPUT_FILE": "{junit}"}}, True),
    ({"env": {"PATH": "/tmp"}}, False), ({"env": {"LD_PRELOAD": "x.so"}}, False), ({"env": {"NODE_OPTIONS": "-r x"}}, False),
    ({"env": ["A=1"]}, False), ({"env": {"bad name": "1"}}, False),
])
def test_regression_config_validation(reg, ok):
    cfg = json.loads(json.dumps(DEFAULTS))
    cfg["regression"].update(reg)
    if ok:
        validate_config(cfg)
    else:
        with pytest.raises(ValueError):
            validate_config(cfg)


def test_pytest_collection_error_keeps_its_module_id(tmp_path):
    body = ('<testsuites><testsuite name="pytest"><testcase classname="" name="tests.test_calc">'
            '<error message="collection failure"/></testcase></testsuite></testsuites>')
    assert junit.parse(_xml(tmp_path, "c.xml", body))["cases"] == {"tests.test_calc": "error"}
