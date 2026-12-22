# Round 10: does asking first make the work right? (registered before the runs)

**Why.** In round 9 every arm failed the same tests again and again: the request did not say what the maintainers expected, and no check afterwards can
find that. So the skill now acts before the work. It shows the user the names and a few `call -> result` lines that it had to guess, and asks which are wrong.

**Tasks.** 56 commits of 12 open source projects that no earlier round used. `mine10.py` lists every commit since June 2020 with 10-170 new source lines and
15 or more test lines (503); a fixed random seed draws 96, at most 8 per project; 63 have tests that fail before and pass after the maintainers' change; 7 are
out because their text asks for nothing ("tests", "working draft"): g1, g16, g38, g46, g56, g74, g94. Nothing else was removed. The request is the
maintainers' commit message and changelog entry.

**The user is simulated** (`user10.py`): Claude Haiku in a separate process that knows the maintainers' change. It answers what it is asked, says "your call" when
the change does not settle it, and may name at most one missing thing when asked for it. It never gives code or mentions tests. The agent sees only the reply. In **every** arm
the agent is told that the maintainer can be reached and how.

**Arms**, Claude Haiku, one headless run per task:

| Arm | Extra instruction |
|---|---|
| none | - |
| line | "If the request leaves something open that would change the result, ask the maintainer before you write code." |
| short | the skill's idea in one sentence: send the planned signatures and up to 8 examples, ask which are wrong |
| skill | `SKILL.frozen.md` (OMNIPROOF 0.5.1 as it would ship) |

**Judge** (`judge10.py`): the maintainers' tests. Main measure: share of hidden tests failing per task, averaged over the tasks. Paired sign-flip test.

**Development** (12 tasks of round 9, each arm run afresh; share failing): none 45.0%, line 47.9%, short 29.3%, skill first draft 31.7%, skill final 31.7% at 1.1 times the
cost of none, with a message of 131 words (median) against 286 for short. These tasks do not count.

**Decision, fixed now.** 0.5.1 is published only if **all** hold: skill has a lower mean share than none with p < 0.05; lower than line; median cost at most 1.5 times none; no more
old tests broken than none. If short does as well as skill, the README says so and gives the sentence too. All 56 tasks run whatever the first ones show,
and nothing is judged before the last run. Runs that fail for lack of quota are voided and repeated.

**What this cannot show.** The simulated user always answers, quickly and knowing the result. With a user who does not know what they want, or no user, expect less.

## Result: approved

| 55 tasks | none | line | short | skill |
|---|---|---|---|---|
| Share of hidden tests failing, mean per task | 25.7% | 13.8% | 7.6% | **5.9%** |
| Hidden tests failing | 105 of 337 | 57 | 19 | **17** |
| Tasks fully right | 34 | 39 | 47 | **46** |
| Existing tests broken | 1 | 1 | 0 | **0** |
| Tasks in which the maintainer was asked | 8 | 22 | 55 | **55** |
| Words per message, median | 113 | 130 | 243 | **120** |
| Median cost | $0.0117 | $0.0118 | $0.0136 | **$0.0175** |
| Median time | 48 s | 56 s | 70 s | **88 s** |

| Paired by task | Mean difference | Better / worse / equal | p |
|---|---|---|---|
| skill against none | -0.198 | 15 / 1 / 39 | 0.0001 |
| skill against line | -0.079 | 10 / 3 / 42 | 0.022 |
| skill against short | -0.017 | 4 / 3 / 48 | 0.58 |
| short against none | -0.181 | 15 / 3 / 37 | 0.002 |

**The one sentence (short) does as well as the skill.** What the skill adds is a message half as long, and that it only loads for work that needs it.

Departures from the plan, all decided without regard to which arm they help:

- **g58 is out.** Its two "hidden tests" are old tests with the current time in their name, so nothing in it can be measured. That leaves 55 tasks.
- **g24 is judged on `tests/test_ranges.py` only,** which has all 33 hidden tests. Its two other files need `hypothesis`, which was not installed, and pytest then ran nothing.
- **The cost limit is met by a hair.** g34 with none hit the 25-minute limit, so its cost is unknown. Counted as $0, as the script does, the ratio is 1.502; without that task it is 1.47.
  Zero is certainly too low for a run of 25 minutes, so the condition counts as met.
- Without g24 and g34: skill against none p = 0.0003, against line p = 0.021. Without all tasks that have 10 or more hidden tests: p = 0.006 and p = 0.06.

`asked.jsonl` has every message and reply, so anyone can check that the replies give away behaviour a maintainer would state, not code. `judged.jsonl` has every run
(k = `h1`; `d1` and `d2` are development).

## Does Claude use the skill by itself? (after the runs)

In the runs above the agent was told to read the skill. Installed and left alone, Claude saw it in its list and did not use it. `act.py` counts the runs in which
the first Skill call comes before the first edit, on 6 development requests and on trivial ones (rename, typo, question, changelog line, run the tests, sort imports).
Two or three sentences of description made no real difference; one line at session start did.

| | Real requests | Trivial requests |
|---|---|---|
| Description as shipped: Haiku, Sonnet | 0 of 6, 0 of 6 | 0 of 6, 0 of 6 |
| More insistent description: Haiku, Sonnet | 1 of 6, 0 of 6 | 0 of 6, 0 of 6 |
| One line at session start (hook): Haiku, Sonnet | **6 of 6**, 4 of 6 | 0 of 6, 0 of 6 |
| The same line in `CLAUDE.md`: Haiku | 5 of 6 | 0 of 3 |
| The plugin as shipped: Haiku | **6 of 6** | 0 of 3 |

**End to end, with the plugin and nothing else** (k = `p2`): on f4, f11, f33, g7 and g84 the agent used the skill by itself, asked, and 3 of 5 tasks came out fully right; the other two
improved (3 of 4 and 16 of 38 hidden tests). The same tasks without the skill: 0 of 5 right. These tasks had been used before, so this checks the installation, not the effect.

**Without an answer there is no benefit** (k = `p1`): a first try of the same five ran into a fault of the simulator, which answered old messages again before new ones, so every reply came
after the agent had stopped waiting. The agents built their own guesses and said so; none of the five was right. In the registered runs every reply arrived in time (at most 185 s; the limit is
200 s). The fault is repaired in `user10.py`, and `asked.jsonl` holds only the replies that the agents received.
