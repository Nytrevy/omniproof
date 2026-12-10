"""Minimal JUnit XML parsing (pytest --junitxml, jest-junit, etc.)."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

# worse outcomes win when the same test id appears more than once (reruns, duplicated names)
_RANK = {"passed": 0, "skipped": 1, "failed": 2, "error": 3}


def parse(path: Path) -> dict:
    """Return {"counts": {...}, "cases": {id: outcome}}. Raises ValueError on unreadable XML.

    `counts` counts every <testcase> element, so a duplicated id can never hide a failure or inflate
    the number of distinct passing tests."""
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as e:
        raise ValueError(f"invalid JUnit XML in {path}: {e}") from None
    cases: dict[str, str] = {}
    counts = {"tests": 0, "passed": 0, "failed": 0, "error": 0, "skipped": 0}
    for tc in root.iter("testcase"):
        cid = f"{tc.get('classname', '')}::{tc.get('name', '')}".strip(":")
        outcome = "passed"
        for child in tc:
            if child.tag in ("failure", "error"):
                outcome = "failed" if child.tag == "failure" else "error"
                break
            if child.tag == "skipped":
                outcome = "skipped"
        counts["tests"] += 1
        counts[outcome] += 1
        if cid not in cases or _RANK[outcome] > _RANK[cases[cid]]:
            cases[cid] = outcome
    return {"counts": counts, "cases": cases}
