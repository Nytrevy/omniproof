"""Requirements that promise conformance to a WHOLE external standard ("follows CommonMark 0.31 entirely").

If nothing in the project defines the standard, the expected values are what the agent remembers of it, and passing its own
examples proves only that. Two live runs were reported VERIFIED this way while 2 and 4 of the 652 official examples failed.
Such a requirement needs a reference the agent did not write: `"reference": "path"` (the official test suite or text),
present before the work and read by the requirement's tests.
"""
from __future__ import annotations

import re

NAMED = re.compile(
    r"(?<![\w-])(CommonMark|GFM|TOML|YAML|JSON[ -]?Schema|JSONPath|JSON Patch|OpenAPI|AsyncAPI|SemVer|Semantic Versioning|"
    r"RFC[ -]?\d{3,5}|ISO(?:/IEC)?[ -]?\d{3,5}(?:-\d+)?|ECMA(?:Script|-\d+)|PEP[ -]?\d+|IEEE[ -]?\d+|UTS ?#?\d+|UAX ?#?\d+|"
    r"ABNT(?: NBR)?[ -]?\d*|W3C|WHATWG|WCAG|POSIX|XML 1\.\d|HTML5|CSS ?\d|SQL[:-]\d+)(?![\w-])", re.I)
WORD = re.compile(r"(?i)\b(especifica[cç][aã]o|specification|spec|standard|norma|padr[aã]o)\b")
TOTAL = re.compile(
    r"(?i)\b(inteir[ao]s?|complet[ao]s?|totalmente|integralmente|na [ií]ntegra|estritamente|qualquer|quaisquer|tod[ao]s?|nenhum[a]?|"
    r"entire(ly)?|complete(ly)?|full(y)?|whole|strict(ly)?|every|any|all|100 ?%)\b")


def names(text: str) -> list[str]:
    seen = {}
    for m in NAMED.finditer(text or ""):
        seen.setdefault(m.group(1).lower(), m.group(1))
    return list(seen.values())


CONFORMS = re.compile(r"(?i)\b(segu\w+|conform\w*|compat[ií]ve(?:l|is)|implement\w*|follow\w*|compl(?:y|iant|iance|ies)|v[aá]lid[ao]s?|valid)\b")


def _own(text: str) -> str:
    text = re.sub(r"\([^()]*\)", " ", text)  # an aside is not the promise
    got = names(text)
    return got[0] if got and TOTAL.search(text) and (WORD.search(text) or CONFORMS.search(text)) else ""


def promised(requirement: dict, task: str = "") -> str:
    """The standard this requirement promises to follow in full, or ''. Naming one for a detail ("dates in ISO 8601")
    is not such a promise: the sentence must also say all/any/entire, or the task must have promised it and this
    sentence go on about "the specification"."""
    text = str(requirement.get("text", ""))
    if _own(text):
        return _own(text)
    bare = re.sub(r"\([^()]*\)", " ", text)
    if TOTAL.search(bare) and re.search(r"(?i)\b(especifica[cç][aã]o|specification|spec)\b", bare):
        for sentence in re.split(r"(?<=[.!?;])\s+|\n+", task):
            if _own(sentence):
                return _own(sentence)
    return ""


def problem(requirement: dict, task: str, baseline_files, changed, test_sources: str) -> str:
    """Why this requirement's expected values have no source, or '' when they do (or none is needed)."""
    std = promised(requirement, task)
    if not std:
        return ""
    ref = str(requirement.get("reference") or "").replace("\\", "/").strip("/")
    ask = (f"ask the user for the official {std} test suite or text, or their agreement to claim only the cases tested")
    if not ref:
        return (f"promises all of {std}, but nothing in the project defines it: the tests hold what the agent remembers of "
                f"the standard, so passing them does not prove conformance; {ask}")
    known = [f for f in baseline_files or [] if f == ref or f.startswith(ref + "/")]
    if not known:
        return f"reference {ref!r} did not exist before the work; {ask}"
    if any(f in set(changed or []) for f in known):
        return f"reference {ref!r} was changed during the work"
    if ref.rsplit("/", 1)[-1] not in test_sources:
        return f"no test of this requirement reads the reference {ref!r}"
    return ""
