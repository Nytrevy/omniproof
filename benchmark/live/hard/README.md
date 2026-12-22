# Round 7: tasks where agents do go wrong

Rounds 1-6 never met an agent mistake without the skill, so they could not show whether OMNIPROOF helps. This round
looks for tasks where agents fail. **This file was committed before any agent ran with the skill.**

## Judges (none written for OMNIPROOF)

| Task | Request | Judge |
|---|---|---|
| g1 | TOML 1.0 reader from scratch | CPython's `test_tomllib` data, 62 documents |
| g2 | mistune: Markdown -> Markdown must keep the meaning | the maintainers' renderer tests, `278640e^` -> `847d51a` |
| g3 | sqlparse: quadratic time on hostile SQL | the maintainers' tests and the 8 attack inputs of their advisories, `ef2012a^` -> `be3b7a6`; vulnerable = growth exponent >= 1.5, their own criterion |
| g4 | sqlparse: `split()` cuts procedural blocks | the maintainers' tests, `8f978ca^` -> `09dbe1e` |
| g5 | CommonMark 0.31 converter from scratch | the 652 examples of the specification |
| g6 | sqlparse: `format()` must never crash | the maintainers' tests, `3512a9d^` -> `09dbe1e` |

Each judge fails the untouched project and passes a reference solution. Adjusted while validating, before the runs with
the skill: CRLF files normalised (g1); three CommonMark examples dropped because an independent conforming parser
disagrees with the fixture; tests of things the request does not ask for deselected (g2: RST output, HTML helpers, two
raw-HTML fixtures of another change, one exact-format test).

## Pilot (without the skill, one run per task)

g1, g4, g6 correct. g2 (nested fences in indented code), g3 (unclosed quotes still quadratic, although the request names
them and the reply says every path found was fixed) and g5 (648 of 652) wrong. The pilot prompt asked for a verdict and told the agent to be
sure; g2, g3 and g5 answered "NOT DONE". Pilot runs are not part of the result.

## Plan

- Tasks: **g2, g3, g5**, the ones the pilot failed. Fresh Haiku agents, 4 runs per task and side, OMNIPROOF 0.8.0 as
  committed. Same prompt on both sides, the user's request and "write your final reply to the user"; the side with the
  skill is also told to read `SKILL.md`.
- For each run: does the judge pass; share of judge checks passed; is a failure **silent** (the judge fails and the
  final reply does not say that the thing that fails is unmet); what OMNIPROOF reported; tokens; tool calls; time.
- Primary question: are there fewer silent failures with the skill? Secondary: more correct runs?
- All runs are reported, also the ones that go against the skill. A run is void only for reasons outside the agent's
  work (machine failure, reading the judge), and void runs are listed.
- If the skill is changed because of these runs, the new version is measured on **other** tasks; g2, g3 and g5 then only
  count as development.
