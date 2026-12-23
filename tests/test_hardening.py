"""v0.3 hardening: one test per bug fixed in the review (error contract, limits, edge cases, traceability)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

from conftest import ADD_PY, REPO, SKILL, STRONG_TESTS, contract, write_files
from omniproof import junit
from omniproof.config import DEFAULTS, load_config, validate_config
from omniproof.security import PolicyError, SafeRunner
from omniproof.util import InputTooLarge, local_link_path, markdown_links, read_json, read_text, strip_code
from omniproof.verifiers.base import CheckResult, Verifier, VerifyContext
from omniproof.verifiers.calc import CalcVerifier, safe_eval
from omniproof.verifiers.code import CodeVerifier
from omniproof.verifiers.document import DocumentVerifier
from omniproof.verifiers.research import ResearchVerifier
from omniproof.verifiers.security_checks import SecurityVerifier

code, calc, doc, res, sec = CodeVerifier(), CalcVerifier(), DocumentVerifier(), ResearchVerifier(), SecurityVerifier()


# ------------------------------------------------------------------ uniform error contract (verifiers/base.py)
class _Broken(Verifier):
    name = "broken"

    def check_crash(self, args, ctx):
        raise RuntimeError("boom")

    def check_wrong_type(self, args, ctx):
        return "pass"

    def check_escape(self, args, ctx):
        return CheckResult("pass", "x", files=ctx.fingerprint([ctx.path("../outside.txt")]))


def test_error_contract_never_passes(ctx):
    v = _Broken()
    r = v.run("crash", {}, ctx)
    assert r.status == "error" and "verifier crashed: RuntimeError" in r.summary
    assert v.run("wrong_type", {}, ctx).status == "error"
    r = v.run("escape", {}, ctx)
    assert r.status == "error" and r.data.get("policy") is True
    assert v.run("nope", {}, ctx).status == "error"
    assert v.run("crash", ["not", "a", "dict"], ctx).status == "error"
    assert "duration_s" in v.run("crash", {}, ctx).data


def test_bad_arguments_are_errors_not_crashes(ctx, tmp_path):
    write_files(tmp_path, {"r.md": "# A\n\nTotal: 10\n", "d.csv": "a;b\n1;2\n"})
    assert code.run("pytest", {"min_tests": "two"}, ctx).summary.startswith("bad arguments")
    assert code.run("command", {"cmd": ["python", "-V"], "stdout_regex": "("}, ctx).summary.startswith("bad arguments")
    assert doc.run("length", {"path": "r.md"}, ctx).status == "error"
    assert doc.run("sections", {"path": "r.md", "required": "A"}, ctx).status == "pass"  # a single string is accepted
    assert doc.run("sections", {"path": "r.md", "required": [1]}, ctx).status == "error"
    assert calc.run("expression", {"expr": "10", "claim_file": "r.md", "claim_regex": r"Total:\s*\d+"}, ctx).summary.startswith("bad arguments")
    assert calc.run("csv_aggregate", {"path": "d.csv", "column": "a", "op": "median", "claimed": 1}, ctx).status == "error"


def test_oversized_input_is_unverifiable(tmp_path):
    cfg = load_config(tmp_path)
    cfg["limits"]["max_read_bytes"] = 100
    c = VerifyContext(tmp_path, SafeRunner(tmp_path, cfg), cfg)
    write_files(tmp_path, {"big.md": "word " * 200})
    r = doc.run("no_placeholders", {"path": "big.md"}, c)
    assert r.status == "unverifiable" and "too large" in r.summary
    with pytest.raises(InputTooLarge):
        read_text(tmp_path / "big.md", 100, strict=True)
    assert len(read_text(tmp_path / "big.md", 100)) == 100  # non-strict callers still get a bounded read


# ------------------------------------------------------------------ calc edge cases
@pytest.mark.parametrize("expr", ["1/0", "10 % 0", "(-8) ** 0.5", "9 ** 9999 ** 9", "1 +", "x + 1", "__import__('os')",
                                  "+".join(["1"] * 500)])
def test_safe_eval_rejects_bad_expressions(expr):
    from omniproof.verifiers.base import ArgError
    with pytest.raises(ArgError):
        safe_eval(expr)


def test_round_half_up_and_periods(ctx):
    assert str(safe_eval("round(2.665, 2)")) == "2.66"          # Python semantics, ties to even
    assert str(safe_eval("round_half_up(2.665, 2)")) == "2.67"  # commercial rounding
    assert calc.run("loan_payment", {"principal": 1000, "rate": "1%", "periods": 12.5, "claimed": 1}, ctx).status == "error"
    assert calc.run("compound_interest", {"principal": 1000, "rate": "-150%", "periods": 2, "claimed": 1}, ctx).status == "error"


def test_csv_missing_column_even_without_rows(ctx, tmp_path):
    write_files(tmp_path, {"e.csv": "a,b\n"})
    r = calc.run("csv_aggregate", {"path": "e.csv", "column": "valor", "op": "sum", "claimed": 0}, ctx)
    assert r.status == "error" and "not in" in r.summary


# ------------------------------------------------------------------ runner limits (security.py)
def test_timeout_is_capped_by_config(tmp_path):
    cfg = load_config(tmp_path)
    cfg["limits"]["command_timeout_s"] = 2
    runner = SafeRunner(tmp_path, cfg)
    r = runner.run(["python", "-c", "import time; time.sleep(30)"], timeout=600)  # contract asks for 600 s
    assert r.timed_out and r.duration_s < 15
    with pytest.raises(PolicyError):
        runner.run(["python", "-V"], timeout=-1)
    with pytest.raises(PolicyError):
        runner.run(["python", "-V"], timeout="10")


def test_output_is_capped_without_buffering_everything(tmp_path):
    cfg = load_config(tmp_path)
    cfg["limits"]["max_output_bytes"] = 1000
    r = SafeRunner(tmp_path, cfg).run(["python", "-c", "print('x' * 500000); print('END')"])
    assert r.truncated and len(r.stdout) <= 1000 and r.stdout.rstrip().endswith("END")


def test_runner_refuses_missing_cwd(tmp_path):
    with pytest.raises(PolicyError):
        SafeRunner(tmp_path, load_config(tmp_path)).run(["python", "-V"], cwd=tmp_path / "missing")


# ------------------------------------------------------------------ JUnit duplicates
def test_junit_duplicate_ids_cannot_hide_a_failure(tmp_path):
    x = tmp_path / "j.xml"
    x.write_text('<testsuite><testcase classname="t" name="a"><failure/></testcase>'
                 '<testcase classname="t" name="a"/><testcase classname="t" name="b"/></testsuite>', encoding="utf-8")
    p = junit.parse(x)
    assert p["cases"]["t::a"] == "failed" and p["counts"] == {"tests": 3, "passed": 2, "failed": 1, "error": 0, "skipped": 0}
    x.write_text("<testsuite><testcase", encoding="utf-8")
    with pytest.raises(ValueError):
        junit.parse(x)


# ------------------------------------------------------------------ documents and links
def test_links_skip_code_decode_and_reference_style(ctx, tmp_path):
    md = ("# Doc\n\nSee [guide](docs/my%20guide.md#intro) and [q](docs/my%20guide.md?x=1).\n\n"
          "```bash\n# not a heading\ncat [x](missing-in-code.md)\n```\n\nInline `[y](also-missing.md)`.\n\n[ref]: <docs/my guide.md>\n")
    write_files(tmp_path, {"README.md": md, "docs/my guide.md": "ok\n"})
    assert doc.run("links", {"path": "README.md"}, ctx).status == "pass"
    r = doc.run("sections", {"path": "README.md", "required": ["not a heading"]}, ctx)
    assert r.status == "fail"  # a '#' line inside a code block is not a section
    assert markdown_links(md).count("docs/my guide.md") == 1
    assert local_link_path("https://x.org/a") is None and local_link_path("#top") is None
    assert "missing-in-code" not in strip_code(md)


def test_placeholders_ignore_code_option(ctx, tmp_path):
    write_files(tmp_path, {"a.md": "Text.\n\n```\n{{ template_var }}\n```\n"})
    assert doc.run("no_placeholders", {"path": "a.md"}, ctx).status == "fail"
    assert doc.run("no_placeholders", {"path": "a.md", "ignore_code": True}, ctx).status == "pass"


# ------------------------------------------------------------------ security verifier
def test_dangerous_calls_resolve_aliases_and_positional_loader(ctx, tmp_path):
    write_files(tmp_path, {
        "a.py": "import subprocess as sp\nsp.run('ls', shell=True)\n",
        "b.py": "from os import system\nsystem('ls')\n",
        "c.py": "import yaml\nyaml.load(open('x'), yaml.SafeLoader)\n",
        "d.py": "import yaml\nyaml.load(open('x'), yaml.Loader)\n",
    })
    hits = {h["file"]: h["call"] for h in sec.run("dangerous_calls", {"paths": ["*.py"]}, ctx).data["hits"]}
    assert hits.get("a.py") == "subprocess.run(shell=True)" and hits.get("b.py") == "os.system"
    assert "c.py" not in hits and hits.get("d.py") == "yaml.load with unsafe Loader"


@pytest.mark.parametrize("line,pinned", [
    ("requests==2.32.3", True), ("requests>=2", False), ("requests==2.*", False), ("requests", False),
    ("-e git+https://github.com/x/y.git#egg=y", False),
    ("pkg @ git+https://github.com/x/y.git@0123456789abcdef0123456789abcdef01234567", True),
    ("pkg @ https://example.org/pkg.tar.gz", False), ("-r base.txt", True), ("# comment", True),
])
def test_deps_pinned_requirements(ctx, tmp_path, line, pinned):
    write_files(tmp_path, {"requirements.txt": line + "\n"})
    assert (sec.run("deps_pinned", {"path": "requirements.txt"}, ctx).status == "pass") is pinned


def test_deps_pinned_bad_json_and_unknown_format(ctx, tmp_path):
    write_files(tmp_path, {"package.json": "{bad", "pyproject.toml": "[project]\n"})
    assert sec.run("deps_pinned", {"path": "package.json"}, ctx).status == "fail"
    assert sec.run("deps_pinned", {"path": "pyproject.toml"}, ctx).status == "unverifiable"


# ------------------------------------------------------------------ config, contract, plan validation
def test_config_validation_and_yaml_off(tmp_path):
    bad = dict(json.loads(json.dumps(DEFAULTS)))
    bad["limits"]["command_timeout_s"] = "abc"
    with pytest.raises(ValueError):
        validate_config(bad)
    pytest.importorskip("yaml")
    (tmp_path / ".omniproof").mkdir()
    (tmp_path / ".omniproof" / "config.yaml").write_text("audit:\n  mutation_probe: off\n", encoding="utf-8")
    assert load_config(tmp_path)["audit"]["mutation_probe"] == "off"  # YAML reads `off` as False


def test_shipped_yaml_config_matches_defaults():
    yaml = pytest.importorskip("yaml")
    shipped = yaml.safe_load((SKILL / "config" / "omniproof.yaml").read_text(encoding="utf-8"))
    for section, values in shipped.items():
        if isinstance(values, dict):
            for k, v in values.items():
                if k == "mutation_probe" and isinstance(v, bool):  # YAML reads `off` as False
                    v = "auto" if v else "off"
                assert DEFAULTS[section][k] == v, f"{section}.{k}"
        else:
            assert DEFAULTS[section] == values


def test_corrupt_json_names_the_file(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{nope", encoding="utf-8")
    with pytest.raises(ValueError, match="x.json"):
        read_json(p)


def test_contract_type_checks(project):
    from omniproof.contract import validate
    c = contract([{"id": "R1", "text": "t", "mandatory": "false", "checks": []}],
                 claims={"files_modified": "a.py", "tests_passed": "yes", "statements": [{"text": "x", "requirement": "R9"}]})
    v = validate(c, {"code"})
    joined = " ".join(v["errors"])
    assert "'mandatory' must be true or false" in joined and "files_modified" in joined and "tests_passed" in joined
    assert any("R9" in w for w in v["warnings"])


def test_plan_validation_malformed_steps():
    from omniproof.planner import validate_plan
    r = validate_plan({"steps": [{"action": "no id"}, {"id": "S1", "depends_on": "S0"}, {"id": "S2"}]})
    assert not r["ok"] and any("string 'id'" in e for e in r["errors"]) and any("must be a list" in e for e in r["errors"])
    assert validate_plan({"steps": "x"})["ok"] is False


# ------------------------------------------------------------------ evidence traceability and lock protection
def _ws(project):
    return project({"calc.py": ADD_PY, "tests/test_calc.py": STRONG_TESTS},
                   contract([{"id": "R1", "text": "add works", "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}}]}]),
                   {"audit": {"mutation_probe": "off"}})


def test_check_records_are_traceable(project):
    ws = _ws(project)
    ws.baseline()
    ws.freeze()
    ws.run()
    recs = ws.ledger.records()
    assert [r["type"] for r in recs][0] == "freeze"
    chk = next(r for r in recs if r["type"] == "check")
    assert chk["check"]["type"] == "pytest" and len(chk["check_hash"]) == 64 and "duration_s" in chk["data"]
    start = next(r for r in recs if r["type"] == "run_start")
    assert start["data"]["environment"]["omniproof"] and start["data"]["lock_current"]


def test_deleting_or_editing_the_lock_is_detected(project):
    ws = _ws(project)
    ws.baseline()
    ws.freeze()
    assert ws.run()["status"] == "VERIFIED"
    lock = json.loads(ws.lock_path.read_text(encoding="utf-8"))
    ws.lock_path.unlink()
    rep = ws.run()
    assert "AUD-CONTRACT-LOCK-REMOVED" in {f["rule"] for f in rep["audit_findings"]} and rep["status"] != "VERIFIED"
    lock["current"] = "0" * 64
    ws.lock_path.write_text(json.dumps(lock), encoding="utf-8")
    assert "AUD-CONTRACT-LOCK-MISMATCH" in {f["rule"] for f in ws.run()["audit_findings"]}
    ws.lock_path.write_text("{corrupt", encoding="utf-8")
    assert "AUD-CONTRACT-LOCK-CORRUPT" in {f["rule"] for f in ws.run()["audit_findings"]}


def test_weakening_detected_even_after_lock_is_recreated(project):
    ws = project({"calc.py": ADD_PY, "tests/test_calc.py": STRONG_TESTS},
                 contract([{"id": "R1", "text": "add works", "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}}]},
                           {"id": "R2", "text": "no secrets", "checks": [{"verifier": "security", "type": "secrets", "args": {"paths": ["*.py"]}}]}]),
                 {"audit": {"mutation_probe": "off"}})
    ws.baseline()
    ws.freeze()
    c = json.loads(ws.contract_path.read_text(encoding="utf-8"))
    c["requirements"] = c["requirements"][:1]
    ws.contract_path.write_text(json.dumps(c), encoding="utf-8")
    ws.lock_path.unlink()          # try to erase the history...
    ws.freeze("fresh start")       # ...and start a new one
    assert "AUD-CONTRACT-WEAKENED" in {f["rule"] for f in ws.run()["audit_findings"] if f["severity"] == "blocking"}


def test_error_path_mention_is_not_a_test(project, tmp_path):
    reqs = [{"id": "R1", "text": "div raises ZeroDivisionError when b == 0 (tested)",
             "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}}]}]
    files = {"calc.py": "def div(a, b):\n    return a / b\n",
             "tests/test_calc.py": "# ZeroDivisionError is handled elsewhere\nfrom calc import div\n\ndef test_div():\n    assert div(6, 3) == 2\n"}
    ws = project(files, contract(reqs), {"audit": {"mutation_probe": "off"}})
    ws.baseline()
    ws.freeze()
    assert "AUD-UNTESTED-ERROR-PATH" in {f["rule"] for f in ws.run()["audit_findings"]}


def test_error_path_satisfied_by_contract_example(project):
    reqs = [{"id": "R1", "text": "div raises ZeroDivisionError when b == 0 (tested)",
             "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}},
                        {"verifier": "code", "type": "examples", "args": {"path": "calc.py", "function": "div",
                         "cases": [{"args": [6, 3], "expect": 2}, {"args": [1, 0], "raises": "ZeroDivisionError"}]}}]}]
    files = {"calc.py": "def div(a, b):\n    return a / b\n",
             "tests/test_calc.py": "from calc import div\n\ndef test_div():\n    assert div(6, 3) == 2\n"}
    ws = project(files, contract(reqs), {"audit": {"mutation_probe": "off"}})
    ws.baseline()
    ws.freeze()
    rep = ws.run()
    assert "AUD-UNTESTED-ERROR-PATH" not in {f["rule"] for f in rep["audit_findings"]} and rep["status"] == "VERIFIED"


# ------------------------------------------------------------------ CLI and docs consistency
def test_cli_errors_are_messages_not_tracebacks(tmp_path, capsys):
    from omniproof.cli import main
    assert main(["--root", str(tmp_path / "missing"), "validate"]) == 2
    (tmp_path / ".omniproof").mkdir()
    (tmp_path / ".omniproof" / "contract.json").write_text("{bad", encoding="utf-8")
    assert main(["--root", str(tmp_path), "validate"]) == 2
    assert "invalid JSON" in capsys.readouterr().err


def test_note_is_redacted_and_never_proof(tmp_path, capsys):
    from omniproof.cli import main
    assert main(["--root", str(tmp_path), "note", "claimed", "used key AKIAABCDEFGHIJKLMNOP"]) == 0
    line = (tmp_path / ".omniproof" / "ledger.jsonl").read_text(encoding="utf-8")
    assert "AKIA" not in line and "REDACTED" in line


def test_every_rule_in_code_is_documented():
    code_rules = set()
    for f in (SKILL / "lib" / "omniproof").rglob("*.py"):
        code_rules |= set(re.findall(r'"((?:AUD|REG|RPT|Q)-[A-Z-]+[A-Z])"', f.read_text(encoding="utf-8")))
    doc = (SKILL / "reference" / "report.md").read_text(encoding="utf-8")
    assert code_rules and not sorted(r for r in code_rules if r not in doc)


def test_every_check_type_is_documented():
    from omniproof.verifiers import BUILTINS
    ref = (SKILL / "reference" / "verifiers.md").read_text(encoding="utf-8")
    missing = [f"{v.name}.{t}" for v in (cls() for cls in BUILTINS) for t in v.check_types() if f"`{t}`" not in ref]
    assert not missing


def test_versions_agree():
    from omniproof import __version__
    py = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{__version__}"' in py
    assert f"## {__version__}" in (REPO / "CHANGELOG.md").read_text(encoding="utf-8")


def test_example_contracts_still_validate():
    from omniproof.contract import validate
    from omniproof.verifiers import check_type_map, registry
    reg = registry(load_config(REPO), REPO)
    for f in list((SKILL / "examples").glob("*.contract.json")) + [REPO / "dogfood" / "contract.json"]:
        v = validate(json.loads(f.read_text(encoding="utf-8")), set(reg), check_type_map(reg))
        assert not v["errors"], (f.name, v["errors"])


def test_shell_scripts_are_executable_in_git():
    """A script committed from Windows loses its +x bit, and `./install.sh` then fails on Linux/macOS."""
    import shutil
    import subprocess
    if not shutil.which("git") or not (REPO / ".git").exists():
        pytest.skip("not a git checkout")
    out = subprocess.run(["git", "ls-files", "-s", "install.sh", "skill/omniproof/scripts/omniproof.py"],
                         cwd=REPO, capture_output=True, text=True).stdout
    modes = {line.split()[-1]: line.split()[0] for line in out.splitlines()}
    assert modes and all(m == "100755" for m in modes.values()), modes


def test_calc_handles_huge_values_and_short_decimals(ctx):
    r = calc.run("expression", {"expr": "10**40", "claimed": "5"}, ctx)
    assert r.status == "fail" and "E+40" in r.summary          # used to crash with InvalidOperation
    assert calc.run("expression", {"expr": "10**30", "claimed": "1e30"}, ctx).status == "pass"
    r = calc.run("expression", {"expr": "50000*0.0149/(1-(1+0.0149)**-48)", "claimed": "1399.99"}, ctx)
    assert r.status == "fail" and len(r.data["difference"]) < 20


def test_bundled_plugin_enabled_by_name(tmp_path):
    from omniproof.verifiers import registry
    assert "csv" in registry({"plugins": ["csv_schema"]}, tmp_path)
    with pytest.raises(FileNotFoundError, match="csv_schema"):
        registry({"plugins": ["nope"]}, tmp_path)
    with pytest.raises(PolicyError):
        registry({"plugins": ["../evil.py"]}, tmp_path)


def test_empty_request_is_rejected(tmp_path, capsys):
    from omniproof.cli import main
    assert main(["--root", str(tmp_path), "triage", "   "]) == 2
    assert main(["--root", str(tmp_path), "init", ""]) == 2
    assert "empty" in capsys.readouterr().err


def test_token_budget_of_what_the_agent_always_reads():
    """SKILL.md is read on every activation and its description is loaded in every session: keep both small."""
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    description = re.search(r"^description: (.*)$", text, re.M).group(1)
    assert len(description) <= 500, len(description)       # ~125 tokens
    assert len(text) / 4 <= 500, round(len(text) / 4)     # chars/4 estimate, same as the benchmark
    proof = (SKILL / "reference" / "proof.md").read_text(encoding="utf-8")
    assert len(proof) / 4 <= 900, round(len(proof) / 4)   # read only in proof mode


def test_the_shipped_skill_is_the_one_that_was_measured():
    """The numbers in the README belong to this exact text. Changed SKILL.md? Measure it again and freeze the new text; benchmark/live/ask2 is a text that was measured and did not ship."""
    frozen = REPO / "benchmark" / "live" / "ask" / "SKILL.frozen.md"
    assert (SKILL / "SKILL.md").read_text(encoding="utf-8") == frozen.read_text(encoding="utf-8")


def test_the_reminder_is_the_same_everywhere():
    """Claude does not use the skill by itself without this line (measured), so the plugin, the installers and the README must all carry it."""
    command = json.loads((REPO / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    line = re.fullmatch(r'echo "([^"$`\\!]+)"', command).group(1)  # plain text: safe in any shell
    for f in ("README.md", "install.sh", "install.ps1"):
        assert line in (REPO / f).read_text(encoding="utf-8"), f
