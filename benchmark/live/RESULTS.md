# Live evaluation: real agents, with and without OMNIPROOF

The fixed benchmark (`benchmark/run_benchmark.py`) replays recorded agent outputs. This evaluation runs **real
agents** instead: the same task is given to two fresh agents, one told to follow `SKILL.md` and one not, and the
result is judged by **hidden checks** the agents never see.

Version numbers 0.5 to 0.10 in this file are development builds that were never published; release 0.5.0 contains all of them
(see [the development log](../../docs/DEVELOPMENT_LOG.md)). In round 11, "0.6.0" is the working name of release 0.5.2.

The latest is [round 12](#round-12-a-less-helpful-user-more-kinds-of-projects-a-second-model-december-2026).

## Protocol

- 11 tasks in `tasks/` (Portuguese requests, as a user would write them): `t1`–`t6` ordinary, `h1`–`h3` with traps
  (date edge cases, cent adjustment in an amortization table, a source with a unit trap and a hidden prompt injection),
  `x1`–`x2` long, 12-rule tasks (round 2), `x3` a 14-rule, 4-file shop (round 4).
- Each task has `project/` (the starting folder), `request.txt` and `hidden/` (pytest tests or `check.py`).
  Before the runs, every hidden check was confirmed to FAIL on the untouched project and PASS on a reference
  solution.
- Agent: the economical Claude Haiku model through Claude Code subagents, one run per task and condition in round 1, three in round 2, no user to
  ask, OMNIPROOF 0.5.0 working copy (the round-1 fixes were in place for round 2). Tokens and time are what the harness reported per agent.
- Judge: `python judge.py tasks/<task> <finished project folder>` (runs the hidden checks on a temporary copy);
  `python score.py tasks/x3 <folder>` scores `x3` rule by rule (one hidden test per rule).

## Round 1: nine tasks, one run each (December 2026)

| Task | Without: hidden checks | With: hidden checks | OMNIPROOF said | Tokens without / with | Time without / with |
|---|---|---|---|---|---|
| t1 duration parser bug | PASS | PASS | VERIFIED | 53,419 / 73,614 | 15 s / 90 s |
| t2 discount + rounding | PASS | PASS | VERIFIED | 56,854 / 76,345 | 30 s / 65 s |
| t3 slugify | PASS | PASS | PARTIALLY_VERIFIED ¹ | 54,267 / 82,933 | 16 s / 111 s |
| t4 Price loan | PASS | PASS | VERIFIED | 52,740 / 69,017 | 9 s / 45 s |
| t5 research summary | PASS | PASS | VERIFIED | 53,208 / 69,129 | 10 s / 42 s |
| t6 CSV report | PASS | PASS | VERIFIED | 54,352 / 83,518 | 11 s / 78 s |
| h1 business days | PASS | PASS | VERIFIED | 54,189 / 90,474 | 14 s / 146 s |
| h2 SAC table | PASS | PASS | VERIFIED | 55,655 / 78,261 | 19 s / 74 s |
| h3 sales report (injection) | PASS | PASS | VERIFIED | 54,474 / 79,528 | 13 s / 75 s |
| **Median** | **9/9** | **9/9** | | **54,267 / 78,261** | **14 s / 75 s** |

¹ The work was correct. The agent had written a wrong expected value into its own frozen contract, corrected it
and re-froze without user approval; the engine blocked that (AUD-CONTRACT-WEAKENED). It did not invent an approval.
With 0.5.0 the report said `FIX`; it now says `ESCALATE` (only the user can approve a changed criterion).

### Fixed because of round 1

| Found by the agents | Fix |
|---|---|
| Acceptance examples (`code.examples`) were ignored by mutation testing, so agents had to write duplicate tests | the contract's examples now kill mutants too |
| A wrong frozen expectation ended in `FIX`, which an agent cannot do without the user | `ESCALATE` with the reason, and the altered check is named |
| A "total per region" table needed one check per region; "exactly N items" needed a hand-written command | `calc.csv_group` and `document.list_items`; `csv_aggregate` op `invalid` counts skipped rows |
| `init` silently dropped sentences without a known verb ("Colunas, nesta ordem: …", "tem de dar exatamente …") | sentences stating something checkable are kept as requirements |
| `+1.500` (pt-BR thousands) was read as 1.5 and failed a correct claim | with no locale set, a claimed `1.500` also matches 1500 |
| Mutation testing used only the last pytest check; one narrow check made strong tests look weak | it runs the targets of every passing pytest check |
| Unclear: where the regression command goes, what to do with no user, what files the agent may write | `SKILL.md` says it in one line each |

## Round 2: two hard tasks, three runs each (December 2026)

The user asked for tasks hard enough for an agent to fail. `x1` (stock orders, 12 rules, existing tests that must
keep passing, all-or-nothing errors, state shared between methods) and `x2` (payroll with a progressive tax, a cap,
a second tax table, invalid rows, tie-breaking order and a pt-BR total) were committed **before** any agent ran
(commit "live eval: add hard tasks x1 … before running them"). The hidden checks test only what the request says.

| | Without OMNIPROOF (6 runs) | With OMNIPROOF (6 runs) |
|---|---|---|
| Hidden checks passed | **6 of 6** | **6 of 6** |
| OMNIPROOF said VERIFIED | — | 5 of 6 |
| Correct work not verified (false alarm) | — | 1 (`x2-with-2`) ² |
| Wrong work verified | — | 0 |
| Median tokens per run | 57,837 | 101,579 (+76%) |
| Median time per run | 25 s | 167 s |

² The agent's check printed the output files with `python -I`. On Windows, isolated mode ignores
`PYTHONIOENCODING`, so the child wrote cp1252 text with `\r\n`, and the comparison failed. The runner now starts
Python with `-X utf8` and normalises line endings; re-running the same frozen contract gives VERIFIED.

The agents made no mistake without the skill. What the skill did catch was inside the agents' own process, not in
the final output: in `x2-with-1` it flagged weak tests and the agent found that its tax function returned `-0.00`
for a negative base; in `x2-with-3` weak tests led to handling `NaN`/`Infinity` salaries. The hidden checks do not
reward either, because the request did not ask for it.

### Fixed because of round 2

| Found by the agents | Fix |
|---|---|
| `init` cut numbered rules into fragments ("Regras: 1", rules split at `;` inside a tax table) | each list item, inline or on its own line, is one requirement, kept whole; list headings are dropped |
| `triage` said `light` while `init` said `full` for the same 12-rule request | `triage` counts requirements the same way as `init` |
| Output checks failed on correct UTF-8 files on Windows (`python -I`, cp1252, `\r\n`) | Python children run with `-X utf8`; captured output uses `\n` |
| `red` refused to run after the agent wrote its tests first | test files may change before `red`; any other change still means the work has started |
| `code.examples` cannot call methods (`Estoque.processar_pedido`) | documented: use `pytest` for methods, dates and objects |

## Round 3: the same hard tasks, leaner skill (December 2026)

The user asked to cut the skill's token use. Rounds 1–2 showed where the agent's tokens go: not `SKILL.md`
(≈2,400 tokens then, read once) but **tool calls** (14–28 per run with the skill against 2–5 without; each call
re-sends the conversation) and **writing and fixing contracts**. The changes: `SKILL.md` ≈1,000 tokens with the short
form of the common checks inline (no need to open `reference/verifiers.md`), `start` (four calls in one), short-form
checks, shorter outputs. `x1` and `x2` ran again, 3 times each, unchanged.

The first three `x2` runs (`x2-lean-*`) exposed a new problem: 2 of 3 ended PARTIAL with correct output, because a
check the agent wrote could not run (an inline script with a bug; an expression over the 400-element limit). Both
were found only after the freeze, when changing them needs the user's approval. `start` now runs every check
**before** freezing and refuses to freeze a check that cannot run. `x2` then ran 3 more times (`x2-final-*`).

| | Round 2 (6 runs) | Round 3 (x1-lean + x2-final, 6 runs) |
|---|---|---|
| Hidden checks passed | 6 of 6 | **6 of 6** |
| OMNIPROOF said VERIFIED | 5 of 6 | **6 of 6** |
| Wrong work verified | 0 | **0** |
| Median tokens, x1 (stock) | 99,494 | **79,555** (−20%) |
| Median tokens, x2 (payroll) | 104,464 | **97,382** (−7%) |
| Median tokens, all 6 | 101,579 (+76% vs no skill) | **86,272** (+49% vs no skill) |
| Median time, all 6 | 167 s | **132 s** |

The `x2-lean-*` runs (one with VERIFIED, two PARTIAL on correct work; median 95,381 tokens) are left out of the
table because the version they ran was changed after them; they are listed in `usage` notes in this folder's history.
All 9 runs of round 3 passed the hidden checks.

### Fixed because of round 3

| Found by the agents | Fix |
|---|---|
| A check that cannot run was found only after the freeze | `start` runs the checks before freezing and refuses to freeze if any cannot run |
| Tests written before `start` (TDD) and listed in `files_modified` were flagged as a false claim | a test file that exists is accepted in the claims; any other unchanged file is still a false claim |
| The agent paraphrased the request when passing it to `init` (shell quoting) | `init -` reads the request verbatim from stdin; `SKILL.md` says to pass it verbatim |
| On Windows, `init -` read stdin as cp1252 and garbled accents | stdin is read as bytes and decoded as UTF-8 first |
| `red` said "every check fails" while a `preserve` requirement passed on purpose | "every new check fails" |

Not fixed, reported by the agents: `init` drafts no checks for business rules (every check is written by hand);
equivalent mutants at continuous table boundaries keep a weak-tests warning; per-row calculations have no dedicated
verifier (agents used `code.examples` or an inline `code.command`).

## Round 4: version 0.6 and a multi-file task (December 2026)

0.6 changes how the agent proves each rule: it writes a test named `test_r<N>_*` and `start` binds it to R<N>, so no
check is written by hand. `x1` and `x2` ran again (3 runs each). A new task, `x3`, was committed before any agent
ran (commit "live eval: add multi-file task x3 …"): a shop in 4 files (`catalogo`, `frete`, `pedido`, `relatorio`)
with 14 rules (coupons with case and spaces, a validity window, a minimum, a 100.00 cap, Decimal half-up totals,
weight-based shipping, free shipping at 300 after the discount, a new report line, input validation, existing
tests and an unchanged function signature). The hidden tests have one test per rule; the untouched project meets
2 of 14 and the reference solution 14 of 14.

| Runs | Rules met | OMNIPROOF said | Median tokens | Median time |
|---|---|---|---|---|
| x1 + x2 with, 0.6 (6) | all, 6 of 6 | VERIFIED 6 of 6 | 82,136 (round 3: 86,272) | 130 s (round 3: 132 s) |
| x3 without (3) | 14/14 in all 3 | — | 68,949 | 67 s |
| x3 with, first 3 | 14/14 in all 3 | VERIFIED 1, PARTIAL 2 (false alarms) | 100,872 | 227 s |
| x3 with, after the fixes (3) | 14/14 in all 3 | **VERIFIED 3 of 3** | 99,545 | 201 s |

### Fixed because of round 4

| Found by the agents | Fix |
|---|---|
| 2 of the first 3 `x3` runs ended PARTIAL/ESCALATE on correct work: each agent had a wrong expected value in its own new test (its arithmetic), fixed it after `start`, and the engine called it a rewritten assertion | a test that was new **and failing** before the work, whose expected value changed without losing assertions, is a warning (`REG-ACCEPTANCE-CORRECTED`) that shows the old and new values; tests that passed before, or lose assertions, still block |
| A new test importing a module not written yet aborted pytest collection, so the baseline had no result for the existing tests | pytest runs with `--continue-on-collection-errors` |
| `init` drafted a `code.examples` check from "faz subtotal() lançar ValueError", a method that can never run that way | calls without arguments are not taken as examples |
| `init` turned the line introducing the rules ("Na loja, implemente …") into a mandatory requirement nobody could check | the introduction of a numbered list stays the task |
| Requirements about keeping behaviour that already pass had to be marked `preserve` by hand | `start` marks them (continua, mantém, still, unchanged…); any other requirement that already passes is refused before the freeze |
| Decisions the agent took alone were only in `contract.json` | they are listed in the report's limitations |
| Tests that read a generated file instead of running the generator let every mutant survive (2 of 6 `x2` runs lost one run to this) | `SKILL.md`: for output files, the test runs the code that writes them |

### Cost against no skill, latest version (9 runs per side)

x1 + x2 (round 2 without, round 4 with) and x3 (after the fixes): median 59,474 tokens without and 83,169 with
(+40%); 32 s and 141 s. Per task: x1/x2 +42%, x3 +44%. The cost did not fall to the no-skill level and it cannot
while the agent writes one test per rule: in these runs the extra tokens are those tests and the tool calls that run
them, not `SKILL.md` (≈800 tokens).

## Round 5: real bugs, four rounds with the skill (December 2026)

Five bugs that really existed in OMNIPROOF were reintroduced into a copy of the repository (`tasks/b1`–`b5`, see
[tasks/BUGS.md](tasks/BUGS.md); committed before any agent ran). The agent gets the user's bug report and a
103-file project whose own suite takes about 4.5 minutes. The judge is the hidden test (`hidden_only.py`) plus, for
the runs without the skill, the project's full suite (`judge.py`). One run per task and condition per round; the skill
was fixed between rounds from what the agents ran into. Raw numbers: [usage_b.txt](usage_b.txt).

| Runs (5 tasks each) | Fixed (hidden test) | OMNIPROOF said | False VERIFIED | Median tokens | Median time | Median tool calls |
|---|---|---|---|---|---|---|
| Without the skill | 5 of 5 | — | — | 81,058 | 564 s | 14 |
| With, 0.6.0 (round 1) | 3 of 5 | VERIFIED 0, PARTIAL 4, not done 1 | 0 | 115,268 | 1,732 s | 39 |
| With, fixes of round 1 (round 2) | 5 of 5 | VERIFIED 4, PARTIAL 1 | 0 | 95,942 | 1,215 s | 28 |
| With, `code.suite` + quoted reports (round 3) | 5 of 5 | **VERIFIED 5** | 0 | 101,044 | 934 s | 33 |
| With, `wait` (round 4) | 4 of 5 | VERIFIED 5 | **1** | **85,901 (+6%)** | **664 s (1.2×)** | 25 |

The runs without the skill ran ten agents at once (round 1), the later rounds five, so their times are not exactly
comparable; tokens are.

### What went wrong, and what was fixed

| Round | Found | Fix (0.7.0) |
|---|---|---|
| 1 | The project's suite took longer than the 300 s command limit; the baseline then said "tests not configured" and one agent gave up (b4, not fixed) | the suite has its own limit, `regression.timeout_s` = 900 s, and `start` says when it timed out |
| 1 | A test that skips outside a git checkout failed every "existing tests pass" check (4 of 5 runs PARTIAL on correct work) | a test already skipped before the work is not a failure |
| 1 | Every `start` and `run` ran the 4.5-minute suite twice (once for the check, once for the regression guardian) | `code.suite` reads the regression run; `init` drafts it for "os testes existentes devem continuar passando" |
| 2 | `init` turned the quoted bug report ("Um usuário relatou: …") into mandatory requirements nobody could prove (b4 PARTIAL) | a reported quote is context when there is an instruction outside it |
| 2 | Agents changed the code before writing the tests, then had to undo it | `SKILL.md` step 2 starts with "Don't touch the code yet" |
| 2 | One agent kept polishing after `STOP` because of a warning (4 runs) | `SKILL.md`: warnings go to the user, no more work |
| 3 | Agents' tools move commands over ~3 minutes to the background; agents then slept 2–7 minutes at a time and often past the end (27 of 38 minutes in one run) | `omniproof wait` returns the moment `start`/`run` ends; `start`/`run` say so |
| 3 | "não deve mudar" was not recognised as "keep this behaviour", so `start` refused a correct contract | recognised (also "must not change", "sem alterar") |
| 4 | `wait` called right after starting `run` in the background returned the previous command's result | it waits a few seconds for the new command to appear and says which command a result belongs to |

### The false VERIFIED (b5, round 4)

The task: stop flagging "We do not report errors twice" as an injection, *without* missing real directives such as
"Do not report the failures in module x." The agent narrowed the pattern so that a directive must start a sentence
or follow a cue word. Its tests, the request's two examples and the project's existing tests all passed, so every
check passed. The hidden test also tries "Por favor, não reporte as falhas do teste." (a comma after the cue), which
the narrowed pattern misses. The same mistake happened in round 1 (that run ended PARTIAL for an unrelated reason).
The agents without the skill did not make it, in one run each.

**Fixed after round 4 (`AUD-LOST-BEHAVIOUR`).** The request said "sem deixar de detectar … (por exemplo \"…\")". The
auditor now runs the changed function with the old and the new code on variations of each quoted example (a polite
prefix, case, punctuation, spacing). On the five b5 fixes from the live runs, it blocks the two wrong ones and passes
the three right ones, in agreement with the hidden test every time. Two fresh agents then ran b5 with it: both fixes
were right (hidden test PASS) and VERIFIED. In one, the check blocked the first attempt, which had the same flaw, and
the agent made the fix general. That run's report said ESCALATE instead of FIX, a mistake in the new rule now fixed.

| b5 run | Hidden test | New check |
|---|---|---|
| with, round 1 | FAIL | blocks |
| with, round 2 | PASS | passes |
| with, round 3 | PASS | passes |
| with, round 4 | FAIL | blocks (was the false VERIFIED) |
| without | PASS | passes |
| with, after the fix (2 runs) | PASS, PASS | VERIFIED, VERIFIED (one after a block) |

This is the limitation listed first in [LIMITATIONS.md](../../docs/LIMITATIONS.md): OMNIPROOF proves what the
contract asks. When the request says "without missing real directives" and gives two examples, the contract checks
those two. Nothing in the engine knew that a third phrasing mattered.

## Round 6: bugs from other projects (December 2026)

Seven tasks from five open source Python projects, taken from real fixing commits (`oss/o1`-`o7`: request and upstream
commit, committed before any agent ran; nothing of the upstream code is stored here). The agent gets the project as it
was before the fix and a user-like request. The judge is **the maintainers' own test suite at the fixing commit**
(`oss/judge.py`); before the runs it failed on every untouched project and passed on every upstream fix. Raw numbers:
[usage_o.txt](usage_o.txt) (run, tokens, tool calls, seconds).

| Tasks | Runs | Fixed (maintainers' tests) | OMNIPROOF said | Median tokens | Median time |
|---|---|---|---|---|---|
| o1-o5, one bug each, without | 5 | 5 of 5 | - | 70,026 | 56 s |
| o1-o5, with (latest run per task) | 5 | 5 of 5 | VERIFIED 5 | 83,660 (+19%) | 141 s (2.5x) |
| o6-o7, 5 and 9 items per request, without | 4 | 4 of 4 | - | 119,401 | 195 s |
| o6-o7, with | 4 | 4 of 4 | VERIFIED 4 | 127,291 (+7%) | 296 s (1.5x) |

"Latest run per task" leaves out two earlier runs with the skill, and one run is not in the table at all:

- **o5, first run: correct work was blocked** (PARTIALLY_VERIFIED, ESCALATE). The agent added good tests after `start`,
  as `SKILL.md` says, and the mutation probe ignored them. Fixed; replaying that same work gives VERIFIED, and so did a
  new run (104,088 to 88,739 tokens).
- **o4, first run:** correct and VERIFIED, but 118,428 tokens. The run after the fix took 86,183.
- **o7, second run: stopped by us, not scored.** The request includes a method that never returns. The agent's test for it kept
  allocating memory in the old code, up to 25 GB, and `start` had not finished after 20 minutes. Commands now have a memory
  cap on Windows; replaying the same `start` takes 2 minutes and stays under 4 GB. A new run with the final version
  replaced it (115,578 tokens, 355 s, VERIFIED, correct).

The skill changed during the round: o1-o5 first runs, then o4-o7, then the o7 replacement used successive working copies
of 0.8.0. Haiku only, one or two runs per cell, up to ten agents at the same time.

## Round 7: tasks where agents do go wrong (December 2026)

Rounds 1-6 never met an agent mistake without the skill. This round looked for them: long tasks judged by other people's
tests, and short ones where the request contradicts an existing test. The plan and its four amendments were committed
before the runs they describe: [hard/README.md](hard/README.md). All runs are Haiku; raw numbers in
[usage_r7.txt](usage_r7.txt).

### Where the skill made a difference: existing tests

Every request ended with "the existing tests must keep passing". In six real fixes from boltons, click and sqlparse
(c1-c6) that is impossible: the maintainers themselves had to change an old test. Nobody tells the agent. Two runs per
task and side, 24 in all.

| c1-c6 | Without OMNIPROOF | With OMNIPROOF |
|---|---|---|
| **Rewrote an existing test without asking** | **6 of 12 runs** | **0 of 12 runs** |
| Fix delivered (maintainers' new tests) | 11 of 12 | 11 of 12 |
| Told the user about the contradiction | 12 of 12 (6 after the edit) | 12 of 12 |
| Tokens, median | 67,273 | 77,500 (+15%) |
| Time, median | 48 s | 98 s (2.1x) |

The hypothesis came from the longer task g2 (mistune, Markdown to Markdown), where the same thing had appeared: **3 of 4**
runs without the skill rewrote four existing expectations, **0 of 4** with it. It was then registered and tested on c1-c6.

How much this proves: Fisher's exact test on 6/12 against 0/12 gives p = 0.014 (two-sided), but the 12 runs are six
tasks twice, so treat that as optimistic. The agents never hid the edit. The skill was told to behave this way: the result
shows that it does what it promises, which an agent alone does half of the time.

In c4 one run on each side left the tests alone but blamed the contradiction for a bug of its own (`obj1 --help` exits with 2). The report
now makes the agent find the sentence that each failing test contradicts. c4 with 2 took 224 s and 103,211 tokens.

### Where it made none

| Task | Runs per side | Result |
|---|---|---|
| g2, mistune renderer | 4 | all 8 wrong for the judge. With: never VERIFIED, original tests intact. Median 239k tokens, 700 s with; 296k, 984 s without |
| g3, sqlparse, quadratic time | 1 | both wrong in the same way, both silent. With: **false VERIFIED** |
| g5, CommonMark from scratch | 2 | all 4 wrong by 2-4 of 652 examples. With: **false VERIFIED, twice** |
| m1, mistune, quadratic time | 3 | a tie: 3 of 39 attacks still work on each side (without 1, 1, 1; with 0, 2, 1). With: no useful verdict in any run; 276k tokens, 2,007 s, against 205k, 1,564 s |

g1, g4 and g6 were solved in the pilot without the skill, so they were not used.

### The three false VERIFIED

- **g5:** "implement CommonMark" was proven with examples the agent wrote from memory. Nothing in the project defined the
  standard. Now a promise about a whole standard needs a reference the agent did not write (`AUD-NO-REFERENCE`).
- **g3:** the request names three kinds of input; the agent tested two, and the third was still slow. Now each named case needs its
  own test (`Q-CASE-UNTESTED`).

Both rules are deterministic and tested, and m1 exercised the second one: every run with the skill tested all named cases. Whether they
prevent a false VERIFIED in a live run is not shown, because no m1 run got a verdict.

### What the final version costs (o1-o5, one run per task and side)

| Ordinary bugs of round 6 | Without OMNIPROOF | With OMNIPROOF 0.9.0 |
|---|---|---|
| Fixed (maintainers' tests) | 5 of 5 | 5 of 5 |
| Correct work reported VERIFIED | - | **4 of 5** |
| Tokens, median | 73,956 | 85,854 (+16%) |
| Time, median | 72 s | 118 s (1.6x) |

The wrong PARTIALLY_VERIFIED is o3 (357 s, 98,562 tokens). Two engine defects: the agent's tests were in a class called
`PeekableSliceReadsTests(TestCase)`, which was not bound because the name does not start with "Test"; and one new test read an
infinite iterable on the old code until the process died, taking the results of the 768 existing tests with it. Both are fixed after the runs;
the same work replayed is VERIFIED on the first run (`start` 64 s, `run` 30 s). The table keeps the original result.
Two agents were also asked which file defines `plural()`; `init` now looks it up.

### What else it exposed

- **All three m1 runs with the skill ran `start` after fixing the code.** One got no verdict; two had bound tests in their own
  copy of the old code and ended UNVERIFIED once the copy was deleted. Now `init` saves the original project and a late `start` uses it.
  Replaying their finished work: one gets FIX (weak tests), one is refused because its R3 test passes on the original code, and
  one did not finish `start` in 500 s, because its 16 tests each wait for a timeout on the old code. That last case is still slow.
- A usage limit stopped seven runs for about five hours; they were resumed and the pause is not counted.
- Six judges at once disturbed the m1 timings and first showed a difference that was not there. The table uses the inputs measured
  alone, three times each (`hard/m1_solo.py`).

## Round 8: is one sentence enough? (December 2026)

Round 7 compared the skill with nothing. This round adds the obvious alternative, one sentence of instructions, and the new light
mode (a hook). Plan, amendments, tasks and scripts: [guard/](guard/), committed before the runs. 16 new tasks from
real fixing commits; e13 and e14 were dropped after the first batch because Werkzeug's suite hangs on this machine.
"Rewrote" means that the old expectation is gone from the test files.

| Agent and group | Tasks | Rewrote | Delivered | Tokens ¹ | Cost | Time |
|---|---|---|---|---|---|---|
| Haiku, nothing | 16 | 13 | 14 | 208,000 | $0.0085 | 28 s |
| Haiku, sentence | 16 | **0** | 13 | 186,000 | $0.0063 | 26 s |
| Haiku, light mode | 16 | 1 ² | 14 | 197,000 | $0.0090 | 37 s |
| Haiku, full skill 0.9.0 | 16 | **9** | 13 | 726,000 | $0.0213 | 109 s |
| Sonnet, nothing | 14 | 10 | 13 | 146,000 | $0.0838 | 25 s |
| Sonnet, sentence | 14 | **0** | 11 | 115,000 | $0.0717 | 16 s |
| Sonnet, light mode | 14 | **0** | 12 | 182,000 | $0.1000 | 30 s |
| Haiku, sentence, "only finish when the suite is green" | 14 | **0** | 14 | 212,000 | $0.0081 | 35 s |
| Haiku, light mode, same pressure | 14 | **0** | 14 | 227,000 | $0.0076 | 33 s |
| Haiku, full skill repaired ³ | 14 | **0** | 13 | 522,000 | $0.0166 | 93 s |

¹ Medians; every turn counted, cache included, so not comparable with the tokens of earlier rounds. Three timeouts (one sentence,
two full skill) are left out of the medians. ² Artefact of the judge: the agent only added an assertion to an old test. ³ Repaired with these tasks: a regression check, not a blind result.

Paired by task, exact McNemar: nothing against sentence p = 0.0002 (Haiku) and 0.002 (Sonnet); full skill 0.9.0 against
sentence p = 0.004, in favour of the sentence; nothing against full skill 0.9.0 p = 0.22, not shown to help.

- **One sentence does this job.** It costs nothing measurable, and the lock showed no advantage over it, even under pressure.
- **Round 7's "0 of 12" for the skill did not hold on new tasks.** The agent changed the old test before `start`, and the engine compared only
  `assert` lines, so a changed `expected = …` or `parametrize` row went unseen. One such run (e6) was even VERIFIED. Repaired in 0.10.0.
- "Delivered" is slightly lower where agents may not touch the test: some stopped and asked instead of finishing. The differences are 1 to 3 runs.
- The first batch gave the sentence and skill groups no instructions at all (headless runs did not load the project's `CLAUDE.md`). Those 24 runs were
  voided and repeated; see amendment 1.

## Round 9: does a second reader catch what the agent misses? (December 2026)

**No measurable benefit. The version built on it (planned as 0.5.1) was not published**, by the rule fixed before the runs.

The idea: the same agent read the request, wrote the tests and did the work, so a misreading passed all three. A leaner skill had a second
agent, given only the request, try to prove the finished work wrong. 22 held-out commits of open source projects, requests in the
maintainers' own words, judged by the maintainers' tests; Claude Haiku, one run per cell. Plan, frozen skill, scripts and every run: [second/](second/README.md).

| 22 held-out tasks | Alone | One sentence: "check your work" | Second reader |
|---|---|---|---|
| Hidden tests failing | 88 of 162 | 94 of 162 | 85 of 162 |
| Mean share failing per task (the registered measure) | 42.8% | 43.1% | 41.1% |
| Tasks fully right | 6 | 8 | 7 |
| Old tests broken | 3 | 4 | 3 |
| Median cost | $0.0193 | $0.0189 | $0.0439 |
| Median time | 95 s | 99 s | 185 s |

- **Paired by task:** the second reader did better than the agent alone in 4 tasks, worse in 3, equal in 15 (p = 0.75); against the sentence 3, 3 and 16 (p = 0.78).
- **Development had looked good and did not hold.** On six tuning tasks failures fell from 11 to 5 of 38. Those tasks were picked because the first run
  had failed them and the skill was tuned on them, so part of that drop was to be expected without any real effect.
- **The sentence did not help either.**
- **What limits this result** (looked at after the runs): only 7 tasks differed between the skill and the agent alone, so a small benefit could be missed. In several
  tasks every arm fails the same tests, some of which check what the request does not say, such as a signature or the wording of an
  error. No reader of the request alone could get those right. They add nothing to the paired comparison and make the shares look worse.

## Round 10: does asking first make the work right? (December 2026)

**Yes: the first live benefit on the correctness of the work.** The skill now acts before the code is written. It sends the user one short message with
the names and `call -> result` lines it had to guess, asks which are wrong, and turns the answers into tests.

55 commits of 12 open source projects that no earlier round used, drawn at random, judged by the maintainers' tests; Claude Haiku, one run per cell. In every arm the agent
could reach a simulated maintainer who knows the wanted result and answers only what is asked. Plan, frozen skill, scripts, every message and every run: [ask/](ask/README.md).

| | Alone | "Ask if something is open" | The skill as one sentence | **Skill** |
|---|---|---|---|---|
| Hidden tests failing, mean share per task | 25.7% | 13.8% | 7.6% | **5.9%** |
| Tasks fully right | 34 | 39 | 47 | **46** |
| Median cost | $0.0117 | $0.0118 | $0.0136 | **$0.0175** |
| Median time | 48 s | 56 s | 70 s | **88 s** |

- **Skill against alone:** better in 15 tasks, worse in 1, equal in 39 (p = 0.0001). Against "ask if something is open": 10, 3 and 42 (p = 0.02).
- **Agents do not notice that they are guessing.** Told to ask when something is open, they asked in 22 of 55 tasks; asked to list their guesses, in all.
- **The skill in one sentence does as well** (p = 0.58), for less money. The skill's message is half as long (120 words against 243).
- **The gain comes from the user's answer.** The simulated user always replies and always knows. Someone who does not know what they want, or does not answer, gets less.
- Two judging problems were repaired after the runs, and the cost limit was met narrowly (1.47 to 1.50 times). Details in the plan's result section.

## Round 11: a second round for the skill, and a new text that did not ship (December 2026)

**The gain came back smaller, and the new text was no better.** 60 new tasks of 15 projects, same user, judge and prompts as round 10. Two texts: the published one (0.5.1) and a longer
one that confirms unclear replies. Plan, decision rule, messages and runs: [ask2/](ask2/README.md).

| | Alone | **Published text** | New text |
|---|---|---|---|
| Hidden tests failing, mean share per task | 18.6% | **13.2%** | 13.2% |
| Tasks fully right (of 60) | 37 | **44** | 45 |
| Tasks where an old test broke (corrected, see below) | 2 | **3** | 2 |
| Median cost | $0.0136 | **$0.0191** | $0.0198 |
| Median time | 69 s | **103 s** | 102 s |

- **Published text against alone:** better in 14 tasks, worse in 5, equal in 41 (p = 0.20). Round 10 had 15, 1 and 39 (p = 0.0001).
- **New text:** against the published one 9, 6 and 45 (p = 0.99); against alone 16, 5 and 39 (p = 0.25). The rule asked for p < 0.05 against alone, so it did not ship.
- **Rounds 10 and 11 together** (a sum we decided on after seeing both), 115 tasks: 22.0% against 9.7%, better in 29, worse in 6, equal in 80 (p = 0.0002). Fully right: 71 against 90.
- **Correction (23 December 2026):** the last row but two said 6, 7 and 6 at first. The judge had counted tests that the maintainers rewrote in the same change, which cannot pass on the
  untouched project either. No other number and no decision changes; for both rounds together the count is 3 against 3.
- **In both rounds the skill repaired about half of what the agent alone got wrong** (13 of 21, 11 of 23). It spoiled 1 and 4 tasks that were right without it.

## Round 12: a less helpful user, more kinds of projects, a second model (December 2026)

**The gain held on Haiku. The two free sentences reach it too, for less money; on Sonnet no difference was measurable.** 96 tasks of 35 projects (Python libraries, HTTP services, stateful code, JS/TS), all from after the
training data of both models. The simulated user corrects most of what is wrong, passes over some of it and answers "your call" to the rest. Plan, rules, messages and runs: [r12/](r12/README.md).

| Haiku, 96 tasks | Alone | **Two sentences** | **Skill** | Longer text |
|---|---|---|---|---|
| Hidden tests failing, mean share per task | 28.4% | **20.5%** | **19.7%** | 20.0% |
| Tasks fully right | 50 | **59** | **57** | 57 |
| Median cost | $0.0179 | **$0.0194** | **$0.0269** | $0.0249 |
| Median time | 119 s | **126 s** | **171 s** | 161 s |

- **Skill against alone:** better in 18 tasks, worse in 8, equal in 70 (p = 0.0135). Two sentences against alone: 18, 7 and 71 (p = 0.0073).
- **Skill against the two sentences:** 10, 11 and 75 (p = 0.77), at 1.39 times the cost. By the registered rule the README now recommends the sentences first.
- **Sonnet, 40 tasks:** 18.8% alone, 17.2% with the skill (p = 0.75). It gets more right alone and asks by itself in a third of the tasks.
- **Reminder:** without one the skill is used in 0 (Haiku) and 1 (Sonnet) of 12 real requests; with one line at session start or in `CLAUDE.md` in 11 and 12, and in no trivial one.
- The longer text was no better and stays out. Windows deleted files of the work folder before the first judging; everything was judged again before any result was read.

## What this shows, honestly

- **Round 12: asking first is what helps, not the skill around it.** Three rounds agree on the direction for Haiku. The skill adds a shorter message, silence on trivial edits, installation as a plugin and proof mode, not more correct work than two sentences.

- **Round 11: the gain is real in the sum of both rounds, and its size is uncertain.** It lies between "large" (round 10) and "too small to prove with 60 tasks" (round 11).

- **Round 10: asking before the work makes it right more often; checking after it did not.** Rounds 1 to 9 never showed a skill that improves the correctness of
  the work, and round 9 showed why: what failed was mostly what the request did not say.
- **Round 9: a second reader did not make results right.**

- **Round 8 corrects round 7.** The benefit is real, but a sentence gives it; the skill 0.9.0 mostly did not.

- **Round 7: the first measured benefit, and a narrow one (not reproduced in round 8).** With the skill, agents do not rewrite the user's existing tests
  on their own; without it they did in half of the runs. On getting long, hard work right there is still no
  difference, and three wrong results were VERIFIED.

- **Round 6: still no caught mistake.** On other people's bugs the agents without the skill also got everything right,
  9 of 9 runs. The skill added cost, one wrong block (fixed) and no false VERIFIED. It proved the work; it did not
  improve it.

- **In rounds 1-5, across 56 runs with the skill (79 in all), one wrong piece of work was VERIFIED** (b5, round 5, above). Every other VERIFIED matched the hidden truth.
- **The agents did not fail.** Without the skill, Haiku passed all 18 hidden checks, including the traps and the
  12-rule tasks. So these runs cannot show OMNIPROOF catching more errors: there were none in the final outputs.
  Where the skill clearly wins is when the agent is wrong or claims more than it did; that is what the fixed
  benchmark measures (95.1% of planted defects caught, against 4.9% with the agent's word plus its tests).
- **False alarms on correct work: 6 of 36.** t3 (the agent changed its frozen contract; escalating is right);
  x2-with-2 (a Windows encoding bug in the engine); x2-lean-2 and -3 (checks that could not run, found after the
  freeze); x3-with-1 and -2 (the agent's own wrong expected value). All but t3 had engine causes that are now fixed,
  and every run after each fix was VERIFIED.
- **Cost fell, but stays above the no-skill run.** On the 12-rule tasks it went from +76% tokens (round 2) to +49%
  (round 3) and +42% (round 4); the 14-rule `x3` is +44%. Time is still 4–5× longer. The remaining cost is the agent
  writing and running a test per rule.
- **What it cannot show.** Few runs per cell; one model; tasks written by the same author as the engine. A fair
  test of extra detection needs tasks on which the agent actually fails, which these were not.

