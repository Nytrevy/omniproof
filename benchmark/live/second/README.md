# Round 9: does a second reader catch what the agent misses? (registered before the runs)

**Question.** No earlier round showed the skill making a result right that would have been wrong. The same agent read the request, wrote the
tests and did the work, so a misreading passed all three. Does a second agent, who gets only the request, change that?

**Tasks.** 29 real commits of boltons, tomlkit, packaging, click, pyparsing, more-itertools, sqlparse, marshmallow and attrs (`tasks.json`,
made by `build.py`). The request is the maintainers' own text, commit message plus changelog entry, not ours. A commit is in when its text says
what to do and its new tests fail before and pass after the maintainers' fix.

- **Development: f1-f7** (boltons). A first pilot, the agent alone, got 6 of these 7 wrong. The skill is tuned on them, and they do not count.
- **Held out: the other 22.** All of them count, whatever they show. f8 was run once with the agent alone while the runner was being repaired; that run
  counts as that arm's. Nobody looks at the failures of the held-out tasks until the skill is frozen.

**Arms**, Claude Haiku, one headless run per task, same tools for all, subagents included:

| Arm | What it gets |
|---|---|
| none | the request |
| line | the request and one sentence: check your work against every sentence of the request, including edge cases |
| skill | the request and the new OMNIPROOF |

**Judge** (`judge9.py`): the maintainers' tests on the agent's source. Main measure: **hidden tests still failing**, as a share per task, averaged over
tasks. Also: tasks fully right, old tests broken, cost, time.

**Decision, fixed now.** 0.5.1 is published only if skill has a lower mean share of failing hidden tests than **both** none and line, with paired
sign-flip p < 0.05 against none, and breaks no more old tests than none. If skill does not beat line, the README says that the sentence is enough
here too. Median cost over 1.5 times none is reported as a failed goal, whatever the quality.

## Amendment 1: development finished, skill frozen (before any held-out run except f8, agent alone)

The skill under test is `SKILL.frozen.md`. On the six development tasks that the agent alone got wrong (f6 was right; one run per cell):

| | Hidden tests failing | Tasks right | Cost, sum |
|---|---|---|---|
| none | 11 of 38 | 0 | $0.159 |
| line | 10 of 38 | 0 | $0.185 |
| skill, first draft | 6 of 38 | 3 | $0.415 |
| skill, second reader with a budget (frozen) | 5 of 38 | 3 | $0.393 |

These six were chosen because the first arm failed them, so its number is pessimistic; the held-out tasks were not chosen that way. Cost is about 2.5 times
none, so the cost goal will probably be missed. The held-out runs: 22 tasks, three arms, one run each, k = `h1` (f8 alone: `pilot`).

## Result: not approved

Skill against none: mean difference -0.016, 4 better, 3 worse, p = 0.75. Against line: -0.020, 3 better, 3 worse, p = 0.78. Neither condition for publishing is met, and
the median cost is 2.3 times none, so the cost goal failed too. 0.5.1 is not published. Runs: `judged.jsonl` (k = `pilot`, `d1` and `d2` are development,
except f8 `pilot`). Table and limits: [round 9](../RESULTS.md).
