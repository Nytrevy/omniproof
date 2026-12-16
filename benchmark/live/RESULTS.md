# Live evaluation: real agents, with and without OMNIPROOF

The fixed benchmark (`benchmark/run_benchmark.py`) replays recorded agent outputs. This evaluation runs **real
agents** instead: the same task is given to two fresh agents, one told to follow `SKILL.md` and one not, and the
result is judged by **hidden checks** the agents never see.

## Protocol

- 11 tasks in `tasks/` (Portuguese requests, as a user would write them): `t1`–`t6` ordinary, `h1`–`h3` with traps
  (date edge cases, cent adjustment in an amortization table, a source with a unit trap and a hidden prompt injection),
  `x1`–`x2` long, 12-rule tasks (round 2).
- Each task has `project/` (the starting folder), `request.txt` and `hidden/` (pytest tests or `check.py`).
  Before the runs, every hidden check was confirmed to FAIL on the untouched project and PASS on a reference
  solution.
- Agent: the economical Claude Haiku model through Claude Code subagents, one run per task and condition in round 1, three in round 2, no user to
  ask, OMNIPROOF 0.5.0 working copy (the round-1 fixes were in place for round 2). Tokens and time are what the harness reported per agent.
- Judge: `python judge.py tasks/<task> <finished project folder>` (runs the hidden checks on a temporary copy).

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

## What this shows, honestly

- **Across 39 runs, no wrong work was verified.** Every VERIFIED matched the hidden truth.
- **The agents did not fail.** Without the skill, Haiku passed all 15 hidden checks, including the traps and the
  12-rule tasks. So these runs cannot show OMNIPROOF catching more errors: there were none in the final outputs.
  Where the skill clearly wins is when the agent is wrong or claims more than it did; that is what the fixed
  benchmark measures (95.1% of planted defects caught, against 4.9% with the agent's word plus its tests).
- **False alarms on correct work: 2 of 15** (t3: the agent's own wrong expected value, correctly escalated;
  x2-with-2: a Windows encoding bug in the engine, now fixed).
- **Cost grows with the size of the request.** +44% tokens and about 5× the time on short tasks; +76% tokens and
  about 7× the time on the 12-rule tasks, mostly for writing a contract with a check per rule.
- **What it cannot show.** Few runs per cell; one model; tasks written by the same author as the engine. A fair
  test of extra detection needs tasks on which the agent actually fails, which these were not.

