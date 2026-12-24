# Round 12: a user who is not an oracle, more than Python libraries, a second model

**Status: finished on 2026-12-23.** Tasks, texts, scripts and decision rules were fixed in the commit that added this folder, before any run. What had to change on the way is listed under "Decision", each point committed before a result was read.

**Scope, fixed before the first run.** The maintainer chose the cheaper version named under "Cost": on Sonnet only `none` and `old` run (80 runs instead of 160). Rule 2c therefore cannot be met, so **the
new text cannot be adopted in this round**, whatever it does on Haiku. Rules 1, 3 and 4 are unchanged. The spending limit drops from $110 to $80. The tables below show the plan as first registered. A file `scope` with the word `cheap` in the work folder selects this version for every script.

## Result

**Asking first helps Claude Haiku again, with a less helpful user and beyond Python libraries. Two free sentences do it as well as the skill, for less. On Claude Sonnet neither a gain nor a loss was measurable.**

| Haiku, realistic user, 96 tasks | none | short (two sentences) | old (the skill) | new text |
|---|---|---|---|---|
| Hidden tests failing, mean share per task | 28.4% | 20.5% | 19.7% | 20.0% |
| Tasks fully right | 50 | 59 | 57 | 57 |
| Existing tests broken | 73 in 8 tasks | 22 in 8 | 22 in 8 | 11 in 8 |
| Existing tests weakened without permission | 3 runs | 0 | 1 | 1 |
| Median cost | $0.0179 | $0.0194 | $0.0269 | $0.0249 |
| Median time | 119 s | 126 s | 171 s | 161 s |

| Difference in failing tests | Points [95% interval] | Better, worse, equal | p |
|---|---|---|---|
| skill - none | -8.7 [-15.6, -2.3] | 18, 8, 70 | 0.0135 |
| two sentences - none | -7.9 [-14.0, -2.3] | 18, 7, 71 | 0.0073 |
| skill - two sentences | -0.8 [-6.1, +4.2] | 10, 11, 75 | 0.77 |
| new text - skill | +0.2 [-5.1, +6.0] | 10, 11, 75 | 0.93 |

62 of the 73 broken tests of `none` come from one uvicorn task, so that row says little.

**The rules, applied as registered**

1. *Met:* the skill fails less than nothing (p = 0.0135). It stays a recommendation.
2. *Not met:* the new text neither beats the old one nor costs little enough (1.29 times `short`, limit 1.15), weakened one test without asking, and did not run on Sonnet. The old text stays.
3. *Applies:* the skill does not beat the two sentences and costs 1.39 times as much. **The README recommends the two sentences first, the skill second.**
4. The line in the session hook and the line in `CLAUDE.md` tie: 11 of 12 real requests on the worse model, no trivial one. The plugin brings the hook, the README gives the line.

| The skill is used by itself, of 12 real requests | description only | hook | `CLAUDE.md` | `AGENTS.md` |
|---|---|---|---|---|
| Haiku | 0 | 11 | 11 | 5 |
| Sonnet | 1 | 12 | 12 | 12 |

On the 12 trivial requests no variant used it. In the run for "description only" on Sonnet one request hit the time limit.

**What decides nothing, but is worth knowing**

- **Sonnet, 40 tasks:** 18.8% failing with nothing, 17.2% with the skill (2 better, 2 worse, 36 equal, p = 0.75); 27 against 30 fully right; $0.21 against $0.29. Left alone, Sonnet asked in 13 of the 40 tasks, Haiku in 11 of 96. On the same 40 tasks Haiku went from 26.1% to 16.8%.
- **Realistic against oracle user, 48 tasks:** the arms lost 3 to 5 points, none of it clear (p = 0.16 to 0.58). A busy user costs less than we feared.
- **By stratum (failing, none / short / old):** Python libraries 32.9 / 25.4 / 30.5, HTTP 26.5 / 23.8 / 21.1, state 22.1 / 19.5 / 14.7, JS/TS 32.0 / 13.2 / 12.5.
- **The skill repaired 11 of the 46 tasks that the agent alone got wrong and spoiled 4 of the 50 it got right;** the sentences 13 and 4. In rounds 10 and 11 the skill repaired about half.
- **Length of the message:** 144 words with the skill, 288 with the sentences (median, Haiku).
- Spent: about $41 at list price for the 608 runs, their messages and the repeats; the activation runs were not metered.

**Reading the weakened tests.** `guard.py diff` reported 55 of the 608 runs. All were read with the arm hidden before the comparison was run. 47 were agreed with the user, asked for by the request itself (sqlite-utils and es-toolkit name
their test updates) or no loss (documentation pages in a folder called `specs`, reformatted lines, additions); the first of these false alarms is fixed in 0.5.3. 8 were made without a word: 5 in `none`, 2 in `old`, 1 in `new`, 0 in `short`.

Data: `judged.jsonl` (every run), `asked.jsonl.gz` (every message and reply), `activation.jsonl`. `python sum12.py` and `python act12.py sum` print the tables from them.

## Why

Rounds 10 and 11 left four gaps: only Claude Haiku, only Python libraries, a user who always knew the answer, and no price limit against the two free sentences of the
README. Round 11 also made the size of the gain uncertain (25.7% to 5.9%, then 18.6% to 13.2%).

## Questions

1. Does the skill still make work right more often than the agent alone, when the user answers like a busy person and half of the tasks are not library functions?
2. Is it worth more than the two sentences, which cost less?
3. Does the longer text that round 11 turned down do better here? It was written for UI, APIs and state, which round 11 did not test.
4. Does it hold on Claude Sonnet, and which reminder makes either model use the skill by itself?

## Arms

| Arm | Extra instruction |
|---|---|
| none | - |
| short | the two sentences of the README |
| old | `SKILL.frozen.md`: the text of 0.5.1, which 0.5.2 ships unchanged |
| new | `SKILL.candidate.md`: the text that missed the rule in round 11 |

In every arm the agent is told that the maintainer can be reached and how the tests run. There is no "current" text beyond `old`: nothing was changed since round 11.

## Runs

| Block | Model | User | Tasks | Arms | Runs |
|---|---|---|---|---|---|
| main | Haiku 5.5 | realistic | 96 | none, short, old, new | 384 |
| oracle | Haiku 5.5 | oracle | 48 of them | short, old, new | 144 |
| sonnet | Sonnet 5.6 | realistic | 40 of them | none, short, old, new | 160 |
| activation (`act12.py`) | both | - | 12 real, 12 trivial requests | description, hook, `CLAUDE.md`, `AGENTS.md` | 192 |

One run per task and arm. The subsets are the first 12 and the first 10 tasks of each stratum in the drawn order. The runs go in blocks that hold every arm of a few tasks, so
an early stop leaves complete pairs.

## Tasks

96 commits of 35 open source projects, all since November 2026. `mine12.py` lists every commit with 10-170 new source lines in 1-4 files and 15 or more test lines; `pick12.py` draws with
a fixed seed, at most 8 per project. A drawn commit is usable if at least one of the maintainers' tests fails before and passes after their change, in two runs. `select12.py` takes the first 24
usable ones of each stratum in the drawn order, at most 3 per project; where that did not fill the stratum, the limit rose to 4 (state) and 6 (JS/TS). The same fix ported to a second branch counts once.

| Stratum | Commits that fit | Drawn | Usable | Taken | Hidden tests | Projects (tasks) |
|---|---|---|---|---|---|---|
| Python libraries | 114 | 73 | 54 | 24 | 344 | networkx (3), markdown-it-py (3), babel (3), packaging (3), pydantic-settings (3), pygments (2), click (2), pyparsing (2), cachetools (1), tomlkit (1), more-itertools (1) |
| HTTP and API | 217 | 85 | 73 | 24 | 211 | authlib (3), hono (3), litestar (3), fastify (3), axios (3), h3 (3), ws (2), uvicorn (2), koa (1), python-multipart (1) |
| State, database, CLI, concurrency | 320 | 63 | 34 | 24 | 110 | datasette (4), llm (4), filelock (4), sqlite-utils (4), clack (3), huey (2), alembic (1), jotai (1), anyio (1) |
| JS/TS libraries | 180 | 40 | 31 | 24 | 87 | qs (6), zod (6), es-toolkit (5), immer (5), fast-check (2) |

43 of the 96 are JavaScript or TypeScript, in three strata. Half of the tasks have 3 hidden tests or fewer. The drawn commits that are not usable: their tests also pass without the change, or
need something this machine lacks (Redis, MongoDB, a C extension, a browser), or take more than 200 seconds.

The request is the maintainers' commit message plus changelog entry, with issue numbers and links removed.

Nothing was left out for its text: we read all 96, and each asks for a change of behaviour or speed.

**Known differences from rounds 10 and 11.** Only commits since November 2026, after the training data of both models. The dependencies are shared, and the projects' own newer releases were
taken out of them (`seal12.py`), since they hold the answer; package downloads are blocked in the runs. Every run folder is made straight from git, and
the clones and the names of the hidden tests lie in a second folder that nothing shown to an agent mentions. JS/TS tasks also occur in the HTTP and state strata, so a stratum is not a language.

## The user

`user12.py`, always Claude Haiku, in a separate process that sees the maintainers' source change (not their tests). The agent sees only the reply.

- **oracle**: round 10's user, word for word.
- **realistic**: the model only lists what is wrong or open in the message. Fixed rules in code then decide what is said:

| Item | Reply |
|---|---|
| critical and wrong | corrected 9 times in 10, at most three |
| secondary and wrong | half corrected, a quarter "whatever makes sense to you", a quarter not mentioned at all |
| not settled by the change | "your call" |
| behaviour missing from the message | named half of the time, and only if the agent asks |
| in 3 tasks of 10 the user is terse | answers the critical lines and nothing else |

"Rest is fine" is said only if nothing was passed over. An internal name that neither the request nor the message contains becomes "a name of your choice". The draws depend on the task and
the position in the list, never on the arm. What the user did with every item is recorded in `asked.jsonl`.

## Measures

- **Main measure:** share of the maintainers' hidden tests that fail, per task, averaged over the 96 tasks of the main block. Hidden tests fail before and pass after the maintainers'
  change, twice. Paired sign-flip test (20,000 draws), 95% interval by bootstrap over tasks.
- Tasks fully right; existing tests broken (tests that pass both with and without the maintainers' change; one whose content they changed counts as hidden, and one that never ran because the new
  test file cannot be loaded without the change counts as neither); existing tests weakened (`guard.py diff`; each hit is read by hand with the arm hidden, and one that the user allowed in the conversation does not count).
- Every run that is not fully right is tested a second time with less load on the machine; a test counts as failed only if it fails both times. Some of the maintainers' tests measure time or open ports.
- Cost, time, turns and tokens. By stratum: description only, no test.

## Decision, fixed now

1. **The skill stays the recommendation** if `old` fails less than `none` with p < 0.05. Otherwise the README leads with the two sentences and says why.
2. **The new text replaces the old one** only if all of these hold:
   - a. it fails less than `old` with p < 0.05; or it ties (the upper end of the interval of new - old is at most +3 points) and its median cost is at most 1.15 times `short`;
   - b. it breaks no more old tests than `none`, and weakens no existing test without permission, on either model;
   - c. on Sonnet it is not more than 5 points worse than `old`.
3. **If `old` does not beat `short` with p < 0.05 and costs more than 1.15 times as much**, the README recommends the two sentences first and the skill second.
4. **Activation:** the reminder that the README recommends is the one with the most real requests, among those with at most 1 of 12 trivial ones, on the worse of the two models.

`sum12.py` applies rules 1 to 3 and refuses while runs are missing. Nothing is judged or read before the last run. The oracle block, the strata and Sonnet alone decide nothing except rule 2c.

**Runs that do not count.** A run that fails for lack of quota, network, or because the simulated user could not answer is set aside and repeated. A run that hits the 25-minute or 150-turn limit
counts as it stands. If the spending limit (`R12_BUDGET`, $110) stops the round, no rule is applied and what there is gets reported as incomplete.

**Changed after the first block (16 runs), before anything was judged.** The whole test suite of datasette, llm and filelock does not finish on this machine, and that of anyio takes minutes. The
agents of all four arms of the first datasette task spent 17 to 25 minutes on it. The prompt of these 13 tasks now says, in every arm, to run only the test files that are needed. The four runs of that task
were set aside and repeated. A run that hits the time limit reports no cost: it now counts as more expensive than the median, not as free.

**Changed after the activation runs, with the 608 main runs finished and none of their results read.** The `CLAUDE.md` variant is void and is repeated. Claude Code loads a project's `CLAUDE.md` only
in a folder that the user has trusted, and the work folder is not one: asked, Claude had not received the line. (Round 8 had met the same thing; the check was missing here.) The void result was 1 of 12
real requests on Haiku and 0 of 12 on Sonnet. `act12.py` now asks Claude first whether the file arrives and stops if it does not; the 48 runs are repeated in a trusted folder (`R12_ACT`). The other three
variants stand. `AGENTS.md` is not loaded at the start by Claude Code in either kind of folder, so that variant shows what Claude does when it comes across the file by itself. Rule 4 is unchanged.

**The main runs are not affected:** there every arm gets its text with `--append-system-prompt`.

**The first judging is void; everything is judged again (written before any result was read).** Two things had happened to the work folder, which lay in the system's temporary folder:

- Windows' clean-up of temporary files (Storage Sense) deleted files that nobody had read for more than 7 days, at 16:23 and 18:19 on 2026-12-23: 3,883 empty files such as `__init__.py` in 387 of the 608
  run folders, after their agents had finished, and unread files of the shared environments. It hit every arm of a task alike. The 384 runs of the main block had ended by 14:55. We noticed it
  because the check for weakened tests reported untouched files as removed. The empty files are put back from each run's first commit; no other file of a run was missing.
- At 17:00 an agent of the oracle block deleted `node_modules` of axios, a link to the shared environment. The three runs of that task (k66, oracle block) are set aside and repeated; no later run used it. The same happened in the first repeat (the project's old version lacks a dependency, so the agent runs `npm ci`, which empties the
  linked folder); in the second repeat each of the three runs had its own copy of the dependencies.

To see what the damage could have changed, the maintainers' own version of all 96 tasks was run in the damaged environments: 93 pass in full, and the 3 others are the axios tasks. So the runs that came
after the clean-up stand. The axios environment is rebuilt. **Do not put `R12_WORK` in a temporary folder.**

The damaged folders had raised the failures of every arm alike: 35.1, 27.2, 26.5 and 26.6% in the void judging, against 28.4, 20.5, 19.7 and 20.0%. The differences are the same.

**A side effect.** During this round the tests of h3 opened pages of h3.dev in the browser of the computer, ten per run: h3's own guard against that does not work when Windows hands over `SYSTEMROOT` in capitals. It changed no
result. `noopen.cjs`, added afterwards, stops it.

**What could not be checked.** The agents' commands were not recorded, so we cannot prove that none of them looked at the maintainers' version. No file of an agent names that folder, and the
access times that the clean-up and our own search had left intact (86% of its files) show no reading during the runs. The account's own global `CLAUDE.md` was loaded in every arm, as in all earlier rounds,
because the runs lie inside the user's home folder. It asks for short answers and few tokens, and says to ask first if a task is expensive and ambiguous. That may raise the number of questions in every arm, `none` included.

## Cost

About **$75** at list price, between $50 and $110. For Haiku this uses the mean cost per run in rounds 10 and 11; for Sonnet it is a calculation, not a measurement: Haiku's tokens at Sonnet's prices.

| Part | Runs | Per run | Sum |
|---|---|---|---|
| main and oracle, Haiku | 528 | $0.017 none and short, $0.023 old and new | $11 |
| simulated user | about 580 messages | $0.002 | $1 |
| sonnet | 160 | $0.28 none, $0.31 short, $0.38 old and new | $54 |
| activation | 192 | $0.01 Haiku, $0.07 Sonnet | $8 |

Without `short` and `new` on Sonnet it is about $46, and rule 2c cannot be applied. Round 11 as a whole cost about $4.

## What this can and cannot show

- With 96 tasks a gain like that of rounds 10 and 11 together (12 points) is found about 95 times in 100, one like that of round 11 alone (5 points) about 40 times.
- Against `short` the interval will be about 3 points wide on each side. A smaller difference stays open, and rule 3 then lets the price decide.
- 40 tasks on Sonnet show only a large effect.
- The realistic user is a set of rules that we wrote, not a person. It still answers within two minutes. Text that people type, and people who change their mind, are not covered.
- The maintainers' tests may ask for details that no message settles. This hits every arm alike.
- The new text costs 1.04 times the old one in round 11, and the old one 1.29 times `short` in round 10, so the cheap tie in rule 2a is unlikely.

## Running it

Built and rehearsed on Windows 11 with Python 3.12 and Node 26; the scripts have paths for other systems, which were not tried.

```bash
export R12_WORK=/some/folder/outside/this/repository       # dependencies and runs
export R12_KEY=/another/folder                             # clones, hidden tests; by default r12key beside the first
bash drive12.sh --dry-run 5                                 # free: a stand-in takes the place of Claude
python judge12.py --dry-run $(python run12.py plan -v | awk 'NR>1{print $2}') && python sum12.py --dry-run

echo cheap > "$R12_WORK/scope"                             # the version that was chosen; without this file all 688 runs
R12_PAID=yes R12_BUDGET=80 bash drive12.sh 5                # PAID: all blocks; it can be started again where it stopped
R12_PAID=yes python act12.py run                            # PAID: activation
python judge12.py $(python run12.py plan -v | awk 'NR>1{print $2}') && python sum12.py
```

To rebuild the tasks: clone the projects of `mine12.py` into `src` in the key folder (`R12_KEY`, by default `r12key` beside the work folder), then `mine12.py`, `envs.sh` and `envpy.sh`, `seal12.py`, `pick12.py`, `build12.py 1 400`, `select12.py`.

| File | |
|---|---|
| `common.py`, `projects.py` | names, texts, the order of the runs; how each project is tested |
| `mine12.py`, `pick12.py`, `build12.py`, `select12.py` | from every commit to the 96 tasks (`tasks.json`, `requests/`) |
| `run12.py`, `batch12.sh`, `drive12.sh`, `spend12.py` | one run, one block, the whole plan, the spending limit |
| `user12.py`, `ask.py` | the simulated user and the agent's way to reach it |
| `judge12.py`, `sum12.py` | the hidden tests, the registered comparison |
| `act12.py`, `trivial.json` | does Claude use the skill by itself? |
| `fake_claude.py` | the stand-in of the dry run |

## Rehearsal

Free: `fake_claude.py` took the place of Claude and of the user's model. It ran the whole main block (384 runs), one oracle and one Sonnet block (28) and the 192 activation runs. Its
"results" mean nothing, but they test the judge: the stand-in leaves the project as it is in arm `none` and copies the maintainers' source in arm `short`, so every `none` run has to come out wrong
with no old test broken, and every `short` run right. That held for all 96 tasks.

It found faults that would have spoiled the paid round, all repaired before this plan was fixed:

- The judge of rounds 10 and 11 counted tests that the maintainers had rewritten as old tests that broke ([corrected there](../ask2/README.md)).
- Run folders were copies of the folders used to validate the tasks. In one of them the browser tests had left screenshots named after the hidden tests.
- The clones and the names of the hidden tests lay beside the run folders, and an environment variable named the place.
- The text cleaning removed lines such as "Fixes for a timeout of 0", which were part of the request.
- Tests that time something failed when many ran at once (now a second try), one that hangs held up all others, and a broken character in an error message stopped the judge.
