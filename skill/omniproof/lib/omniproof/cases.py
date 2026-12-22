"""The cases a requirement names one by one: "for example unclosed delimiters and quotes, and long tuple lists".

A requirement with one passing test counts as proven, so a list inside it hides omissions. In a live run the request
named three kinds of hostile input, the agent tested two, never mentioned the third (still broken) and got VERIFIED.
`init` lists the named cases (a, b, c...) and `start` wants each one covered by a test: `test_r3b_unclosed_quotes`,
or `test_r3ab_...` for one test that covers two.

Text heuristics: a list that cannot be split with confidence is left alone.
"""
from __future__ import annotations

import re

KEYWORD = re.compile(
    r"(?i)\b(por exemplo|tais como|inclu(?:sive|indo)|for example|for instance|such as|e\.g\.|including|especially)\b[:,]?\s*")
# a colon opens a list of cases only after words like "all the constructs that can appear: IF, CASE, FOR"
COLON = re.compile(r"(?i)\b(?:tod[ao]s?|qualquer|quaisquer|cada|seguintes?|all|any|every|each|following)\b[^.:;]{0,120}(?<=\w):\s+(?=\S)")
SENTENCE_END = re.compile(r"(?<!e\.g)(?<!i\.e)(?<!etc)[.;!?](?=\s|$)|\n")
SPLIT = re.compile(r"(?i)\s*,\s*(?:e|ou|and|or)\s+(?:também\s+)?|\s*,\s*|\s+(?:e|ou|and|or)\s+(?!(?:nunca|n[aã]o|que|já|never|not|that|is|are|then|"
                   r"depois|assim|so)\b)")
LEAD = re.compile(r"(?i)^(?:(?:com|em|n[ao]s?|para|de|d[ao]s?|por|sem|with|in|on|for|of|by|the|an?|o|a|os|as|uma?s?|quando|when|se|if)\s+)+")
CONTINUES = re.compile(r"(?i)^(?:nunca|n[aã]o|que|never|not|that|which|usando|using|etc)\b")
FINITE = re.compile(r"(?i)\b(?:deve[mr]?|deveria\w*|tem que|t[eê]m que|precisa\w*|must|should|shall|retorna\w*|returns?|lan[cç]a\w*|raises?|"
                    r"fica\w*|vira\w*|sai\w*|continu\w+)\b")
MAX_CASES, MAX_WORDS = 8, 12


def _blank(m) -> str:
    return " " * len(m.group(0))


def split(segment: str) -> list[str]:
    parts: list[str] = []
    for raw in SPLIT.split(segment):
        p = (raw or "").strip(" .:")
        if not p or re.fullmatch(r"(?i)etc\.?|e outros|and others|and so on", p):
            continue
        if parts and CONTINUES.match(p):
            parts[-1] += " " + p
        else:
            parts.append(p)
    return [q for q in (LEAD.sub("", p).strip() for p in parts) if q]


def extract(text: str) -> list[str]:
    """The named cases of one requirement, or [] when it names fewer than two or the list is not clear."""
    masked = re.sub(r"\([^()]*\)|`[^`]*`|\"[^\"]*\"", _blank, text)
    for m in [*KEYWORD.finditer(masked), *COLON.finditer(masked)]:
        rest = masked[m.end():]
        end = SENTENCE_END.search(rest)
        seg = re.sub(r"\([^()]*\)", " ", text[m.end():m.end() + (end.start() if end else len(rest))])
        if re.search(r"[()`\"{}]|\w=\s", seg):  # code or quoted text: `code.examples` handles those
            continue
        if re.search(r"(?i)\s(?:ou|or)\s+[^,]*$", seg) and re.search(r"(?i)\b(?:an?|uma?|some|algum)\s+(?:\w+\s+){1,3}$", text[:m.start()]):
            continue  # "a tool such as ruff or black": alternatives, not cases
        items = list(dict.fromkeys(re.sub(r"\s+", " ", i) for i in split(seg)))
        if 2 <= len(items) <= MAX_CASES and all(len(i.split()) <= MAX_WORDS and ":" not in i and re.search(r"[^\W\d]{2}", i) for i in items) \
                and not any(FINITE.search(i) for i in items):
            return items
    return []


def letter(i: int) -> str:
    return chr(ord("a") + i)


def missing(requirement: dict, tagged: dict[str, dict[str, set]] | None) -> list[tuple[str, str]]:
    """[("b", "quotes that never close")]: named cases without a test. `tagged` is binding.letters(): requirement id ->
    letter -> test files. `"cases_covered": {"b": "where"}` in the contract is for tests this cannot see (other languages)."""
    named = requirement.get("cases") or []
    said = requirement.get("cases_covered") or {}
    have = (tagged or {}).get(str(requirement.get("id", "")).upper(), {})
    return [(letter(i), str(c)) for i, c in enumerate(named)
            if letter(i) not in have and not str(said.get(letter(i), "")).strip()]
