# Round 11: is a new text better than the published one? (plan registered before the runs, result at the end)

<sub>"0.6.0" below is the working name of the build that was released as 0.5.2. The plan is left as it was registered.</sub>

**Why.** 0.6.0 changes `SKILL.md`: one short confirmation when the user's reply can be read in two ways or rejects half of the lines; what the user adds becomes a test; conflicts
with existing tests go into the first message; examples can describe a state or an action, not only a call; the riskiest guesses come first; "just do it" is respected. The numbers of
[round 10](../ask/README.md) belong to the 0.5.1 text, so the new text needs its own.

**Where the changes come from.** From reading the failures of round 10, so those tasks cannot test them. Rereading the raw data corrected part of the reasoning:

| Case | What happened |
|---|---|
| g24 | The user added a point about `===`; the agent called it out of scope. A confirmation could help. |
| g54 | The agent did test what the user added, but chose the opposite behaviour. The miss was not asking. |
| g29 | Failed on `param.default`, which the user had named under "what did I leave out?", not on the conflict with an old test. |
| g73 | Reported the conflict in its first message and failed on something else. |
| g2 | The simulated user's reply contradicts the maintainers' tests. No instruction can fix that. |

**Tasks.** 60 commits of 15 open source projects that no earlier round used, from the same list as round 10 (407 commits left). A fixed seed draws 108, at most 11 per project; 72 have
tests that fail before and pass after the maintainers' change. Out before any run: g159, g196 and g156, whose text asks for no behaviour (test format, packaging, an internal
rewrite), and g169, whose test names change from run to run. A second seed draws 60 of the remaining 68. Every hidden test was checked to pass twice on the maintainers' version and to
fail on the original.

**Arms**, Claude Haiku, one headless run per task: **none**; **old** (`../ask/SKILL.frozen.md`, 0.5.1); **new** (`SKILL.frozen.md`, 0.6.0). User, judge and prompts are those of round 10.

**Decision, fixed now.** The new text ships only if **all** hold; otherwise 0.6.0 keeps the 0.5.1 text:

1. its mean share of failing hidden tests is at most 2 points above old;
2. it is lower than none with p < 0.05 (paired sign-flip test);
3. its median cost is at most 1.15 times old;
4. it breaks no more old tests than old.

All 60 tasks run whatever the first ones show, and nothing is judged before the last run. Runs that fail for lack of quota are voided and repeated.

**What this cannot show.** With 60 tasks and one run each, a small difference between old and new stays invisible: passing means "no sign of being worse", not "better". The simulated user
always replies and knows the result. Python libraries only, so the wording for UI, APIs and games is not tested, and neither is "just do it".

**Development** (the five tasks above, which do not count; hidden tests failing, old text then new): g24 4, 3; g2 4, 3; g29 2, 0; g54 1, 0; g73 2, 2. The new text cost 1.3 times as much on them.
A first draft with the confirmation inside "Build it" never triggered it, so the reply became a step of its own.

## Result (added after the runs)

**The new text does not ship.** All 180 runs finished, none was voided, every message got a reply (the slowest after 19 seconds). The 54 runs that were not fully right were judged a second time,
with the same verdicts. 418 hidden tests count: 2 of g153 do not pass reliably on the maintainers' own version.

| | none | old (0.5.1) | new |
|---|---|---|---|
| Hidden tests failing, mean share per task | 18.6% | 13.2% | 13.2% |
| Hidden tests failing, total | 81 | 63 | 57 |
| Tasks fully right | 37 | 44 | 45 |
| Old tests broken (tasks), corrected | 2 (2) | 12 (3) | 2 (2) |
| Runs that wrote to the user more than once | 2 | 5 | 16 |
| Median cost | $0.0136 | $0.0191 | $0.0198 |
| Median time | 69 s | 103 s | 102 s |

| Rule | Result | |
|---|---|---|
| 1. at most 2 points above old | +0.1 points | met |
| 2. lower than none, p < 0.05 | 5.3 points lower, p = 0.25 | **not met** |
| 3. median cost at most 1.15 × old | 1.04 | met |
| 4. breaks no more old tests than old | 2 against 12 | met |

**Correction (23 December 2026).** The two lines on old tests first read 12 (6), 16 (7), 7 (6) and 7 against 16. `judge10.py` counted every test that passes after the maintainers' change and
passed before it with the old test files, including tests whose content the maintainers changed at the same time. Those fail on the untouched project too, so they are not breakage. The runs were
recounted against the untouched project; `judged.jsonl` keeps the judge's original numbers. Found while preparing round 12, whose judge separates the two.

**How to read it.**

- The old text would not have met rule 2 here either (p = 0.20). So this round does not say that the new text is worse. It says that it brought no visible gain, and without one the shorter, twice
  measured text stays.
- The confirmation did what it was written for: three times as many second messages. That did not lower the failures.
- **g139 weighs most against both texts:** 6 of 6 hidden tests fail with the skill, none without it. The simulated user described the wanted result only in part; the agent alone met the new tests but
  failed 6 that the maintainers had rewritten. The task counts like any other.
- The old text and the agent alone were compared in round 10 too. The sum of both rounds is in [RESULTS.md](../RESULTS.md); it was decided on after the runs.

Every run: `judged.jsonl`. Every message and reply: `asked.jsonl`.
