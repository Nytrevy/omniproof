"""JUnit XML parsing for any test runner: pytest, jest (jest-junit), go (gotestsum / go-junit-report),
cargo (cargo-nextest), Maven Surefire, Gradle, dotnet and others that write the common JUnit format."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

# worse outcomes win when the same test id appears more than once (reruns, duplicated names, several files)
_RANK = {"passed": 0, "skipped": 1, "failed": 2, "error": 3}
MAX_XML_BYTES = 50_000_000
# `status` / `result` attributes used by some runners instead of child elements
_STATUS = {"skipped": "skipped", "skip": "skipped", "notrun": "skipped", "disabled": "skipped", "ignored": "skipped",
           "pending": "skipped", "failed": "failed", "fail": "failed", "failure": "failed", "error": "error",
           "errored": "error", "passed": "passed", "pass": "passed", "success": "passed", "run": "passed"}


def _tag(el) -> str:
    """Element name without an XML namespace."""
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def _outcome(tc) -> str:
    """Final outcome of one <testcase>. Retry markers (flakyFailure, rerunFailure…) do not count: only the final
    <failure>/<error>/<skipped> does, as in Surefire and cargo-nextest."""
    for child in tc:
        t = _tag(child)
        if t == "failure":
            return "failed"
        if t == "error":
            return "error"
    for child in tc:
        if _tag(child) == "skipped":
            return "skipped"
    status = (tc.get("status") or tc.get("result") or "").strip().lower()
    return _STATUS.get(status, "passed")


def _walk(el, suite: str, out: list):
    """Collect (id, outcome) for every <testcase>, naming class-less cases after the enclosing <testsuite>."""
    t = _tag(el)
    if t == "testcase":
        # only a missing classname falls back to the suite: pytest writes classname="" for collection errors,
        # and the regression guardian relies on that id ("tests.test_x") to tell broken from removed tests
        cls = el.get("classname", el.get("class", suite))
        name = el.get("name") or ""
        out.append((f"{cls}::{name}".strip(":"), _outcome(el)))
        return
    if t == "testsuite":
        suite = el.get("name") or suite
    for child in el:
        _walk(child, suite, out)


def parse(path: Path) -> dict:
    """Return {"counts": {...}, "cases": {id: outcome}} for one report. Raises ValueError on unusable XML.

    `counts` counts every <testcase> element, so a duplicated id can never hide a failure or inflate
    the number of distinct passing tests."""
    return parse_many([path])


def parse_many(paths) -> dict:
    """Merge several JUnit reports (e.g. one file per Go package or per Gradle class)."""
    cases: dict[str, str] = {}
    counts = {"tests": 0, "passed": 0, "failed": 0, "error": 0, "skipped": 0}
    for path in paths:
        for cid, outcome in _cases(Path(path)):
            counts["tests"] += 1
            counts[outcome] += 1
            if cid not in cases or _RANK[outcome] > _RANK[cases[cid]]:
                cases[cid] = outcome
    return {"counts": counts, "cases": cases}


def _cases(path: Path) -> list:
    try:
        size = path.stat().st_size
        if size > MAX_XML_BYTES:
            raise ValueError(f"JUnit XML {path} is too large ({size} bytes)")
        data = path.read_bytes()
    except OSError as e:
        raise ValueError(f"cannot read JUnit XML {path}: {e}") from None
    head = data[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in data.lower():
        # JUnit reports never need a DTD; refusing it rules out entity-expansion attacks
        raise ValueError(f"JUnit XML {path} declares a DOCTYPE/ENTITY, which is not allowed")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise ValueError(f"invalid JUnit XML in {path}: {e}") from None
    if _tag(root) not in ("testsuites", "testsuite", "testcase", "testrun"):
        raise ValueError(f"{path} is not a JUnit report (root element <{_tag(root)}>)")
    out: list = []
    _walk(root, "", out)
    return out
