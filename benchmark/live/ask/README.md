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
