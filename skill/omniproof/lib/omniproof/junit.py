"""Minimal JUnit XML parsing (pytest --junitxml, jest-junit, etc.)."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path


def parse(path: Path) -> dict:
    tree = ET.parse(path)
    root = tree.getroot()
    cases = {}
    for tc in root.iter("testcase"):
        cid = f"{tc.get('classname', '')}::{tc.get('name', '')}".strip(":")
        outcome = "passed"
        for child in tc:
            if child.tag in ("failure", "error"):
                outcome = "failed" if child.tag == "failure" else "error"
                break
            if child.tag == "skipped":
                outcome = "skipped"
        cases[cid] = outcome
    counts = {"tests": len(cases), "passed": 0, "failed": 0, "error": 0, "skipped": 0}
    for o in cases.values():
        counts[o] += 1
    return {"counts": counts, "cases": cases}
