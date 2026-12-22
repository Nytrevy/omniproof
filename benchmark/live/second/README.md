# Round 9: does a second reader catch what the agent misses? (registered before the runs)

**Question.** No earlier round showed the skill making a result right that would have been wrong. The same agent read the request, wrote the
tests and did the work, so a misreading passed all three. Does a second agent, who gets only the request, change that?

**Tasks.** 29 real commits of boltons, tomlkit, packaging, click, pyparsing, more-itertools, sqlparse, marshmallow and attrs (`tasks.json`,
made by `build.py`). The request is the maintainers' own text, commit message plus changelog entry, not ours. A commit is in when its text says
what to do and its new tests fail before and pass after the maintainers' fix.

- **Development: f1-f7** (boltons). A first pilot, the agent alone, got 6 of these 7 wrong. The skill is tuned on them, and they do not count.
- **Held out: the other 22.** All of them count, whatever they show. f8 and f9 were run once with the agent alone while the runner was being repaired;
  those two runs count as that arm's. Nobody looks at the failures of the held-out tasks until the skill is frozen.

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
