"""Contract review: find weak acceptance criteria BEFORE the work starts.

The auditor finds weak proof after the work; by then the agent has already built against a vague target. This module
looks only at the contract (and the request it came from) and says what would make the proof weak, so it can be fixed
while it is still cheap: at `omniproof review` and at `omniproof freeze`.

It never runs anything and never approves anything. Blocking findings stop the freeze unless the user accepts them.
"""
from __future__ import annotations

import re

from . import cases, standards
from .auditor import BEHAVIOUR, STRUCTURAL_TYPES, required_exceptions
from .requirements import VAGUE, extract_examples
from .security import is_trivial_command

PROOF_CATEGORIES = ("software", "automation", "calculation")


def _f(severity, rule, message, requirement=None):
    d = {"severity": severity, "rule": rule, "message": message}
    if requirement:
        d["requirement"] = requirement
    return d


def _vague_terms(text: str) -> list[str]:
    return sorted({v for v in VAGUE if re.search(r"(?<![\w-])" + re.escape(v) + r"s?(?![\w-])", text, re.I)})


def review(contract: dict, analysis: dict | None = None, tagged: dict | None = None) -> list[dict]:
    """Findings about the contract itself. `analysis` is .omniproof/analysis.json from `omniproof init`, if any."""
    F = []
    category = contract.get("category", "software")
    reqs = [r for r in contract.get("requirements", []) if isinstance(r, dict)]
    example_fns, example_raises = set(), set()
    for r in reqs:
        for c in r.get("checks", []) or []:
            if isinstance(c, dict) and c.get("verifier") == "code" and c.get("type") == "examples":
                a = c.get("args") or {}
                example_fns.add(str(a.get("function", "")).split(".")[-1])
                example_raises |= {str(x.get("raises")).split(".")[-1] for x in a.get("cases") or []
                                   if isinstance(x, dict) and x.get("raises")}
    for r in reqs:
        rid, text, mand = r.get("id"), str(r.get("text", "")), r.get("mandatory", True)
        checks = [c for c in r.get("checks", []) or [] if isinstance(c, dict)]
        real = [c for c in checks if c.get("verifier") != "none"]
        if mand and not checks:
            F.append(_f("blocking", "Q-NO-CHECK", "mandatory requirement has no check: write a test named test_" + str(rid).lower() + "_... (or add a check)", rid))
        if mand and any(c.get("verifier") == "none" for c in checks):
            F.append(_f("warning", "Q-UNCHECKABLE", "mandatory requirement declares part of it uncheckable: it will "
                        "stay UNVERIFIED. Agree this with the user now, or make that part optional", rid))
        types = {(c.get("verifier"), c.get("type")) for c in real}
        if mand and types and types <= STRUCTURAL_TYPES and BEHAVIOUR.search(text) and category in PROOF_CATEGORIES:
            F.append(_f("blocking", "Q-STRUCTURAL-ONLY", "behaviour would be 'proven' only by file existence/content: "
                        "add a check that runs it (code.pytest, code.command, code.examples, calc.*)", rid))
        for c in real:
            argv = (c.get("args") or {}).get("cmd")
            if c.get("type") == "command" and argv and is_trivial_command(argv):
                F.append(_f("blocking", "Q-TRIVIAL-CHECK", f"command cannot fail, so it proves nothing: "
                            f"{' '.join(map(str, argv)) if isinstance(argv, list) else argv}"[:160], rid))
        lost = cases.missing(r, tagged) if mand and real and tagged is not None else []
        if lost:
            F.append(_f("blocking", "Q-CASE-UNTESTED", f"the request names these cases and no test covers them: "
                        + "; ".join(f"{k}) {c}" for k, c in lost)
                        + f". Name the test after the case (test_{str(rid).lower()}{lost[0][0]}_...), or after several "
                        f"(test_{str(rid).lower()}ab_...)", rid))
        vague = _vague_terms(text)
        if vague:
            F.append(_f("warning", "Q-VAGUE", f"vague term(s) {vague}: replace them with a number or an observable "
                        "result, or the checks will decide what they mean", rid))
        if mand and category in PROOF_CATEGORIES:
            missing = [e for e in required_exceptions(text) if e not in example_raises]
            if missing:
                F.append(_f("info", "Q-ERROR-PATH", f"the requirement says it raises {missing}: add an example "
                            "with \"raises\" now, or the run will need a test that asserts it", rid))
    task = str(contract.get("task", ""))
    for r in reqs:
        std = standards.promised(r, task)
        if r.get("mandatory", True) and std and not r.get("reference"):
            F.append(_f("warning", "Q-NO-REFERENCE", f"promises all of {std}: your own examples cannot prove that. If its "
                        "official test suite or text is in the project, test against it and set \"reference\": \"<path>\"; "
                        "if not, the requirement will end UNVERIFIED: tell the user, and say which part you did test", r.get("id")))
    unused = sorted({e["function"] for e in extract_examples(task) if e["function"].split(".")[-1] not in example_fns})
    tested = any(c.get("bound_by") for r in contract.get("requirements", []) for c in r.get("checks") or []
                 if isinstance(c, dict))
    if unused and not tested:  # tests may use the examples (methods can only be tested there), and `start` bound some
        F.append(_f("warning", "Q-EXAMPLES-UNUSED", f"the request gives concrete examples for {unused} but no "
                    "code.examples check uses them: they are the cheapest acceptance test you have"))
    open_q = [q for q in (analysis or {}).get("ambiguities", []) if isinstance(q, dict)]
    if open_q and not contract.get("decisions"):
        F.append(_f("warning", "Q-OPEN-QUESTIONS", f"{len(open_q)} question(s) from the analysis have no recorded "
                    "answer: ask the user and record each answer in \"decisions\" before freezing. First: "
                    + str(open_q[0].get("question", ""))[:120]))
    return F


def summary(findings: list[dict]) -> dict:
    blocking = [f for f in findings if f["severity"] == "blocking"]
    return {"ok": not blocking, "blocking": len(blocking),
            "warnings": sum(1 for f in findings if f["severity"] == "warning"), "findings": findings}
