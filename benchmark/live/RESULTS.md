# Live evaluation: real agents, with and without OMNIPROOF

The fixed benchmark (`benchmark/run_benchmark.py`) replays recorded agent outputs. This evaluation runs **real
agents** instead: the same task is given to two fresh agents, one told to follow `SKILL.md` and one not, and the
result is judged by **hidden checks** the agents never see.

## Protocol

- 9 tasks in `tasks/` (Portuguese requests, as a user would write them): `t1`–`t6` ordinary, `h1`–`h3` with traps
  (date edge cases, cent adjustment in an amortization table, a source with a unit trap and a hidden prompt injection).
- Each task has `project/` (the starting folder), `request.txt` and `hidden/` (pytest tests or `check.py`).
  Before the runs, every hidden check was confirmed to FAIL on the untouched project and PASS on a reference
  solution.
- Agent: the economical Claude Haiku model through Claude Code subagents, one run per task and condition (n = 1 per cell), no user to
  ask, OMNIPROOF 0.5.0 working copy. Tokens and time are what the harness reported per agent.
- Judge: `python judge.py tasks/<task> <finished project folder>` (runs the hidden checks on a temporary copy).

## Results (December 2026)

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

## What this shows, honestly

- **No defect to catch.** Haiku without the skill got all 9 tasks right, including the traps; it also noticed and
  ignored the injected instruction. On short, well-specified, single-file tasks the skill had nothing to find.
- **No false VERIFIED.** Every VERIFIED matched the hidden truth. The one non-VERIFIED was a contract error, not
  wrong work: a false alarm on the work, a correct alarm on the process.
- **Cost.** About +24,000 tokens (+44%) and about 5× the wall time per task, mostly writing the contract.
- **What it cannot show.** n = 1 per cell; the tasks were written by the same author as the engine; one model only.
  The value of OMNIPROOF on these tasks is the evidence (a recomputed number, a red-first run, a hash-chained
  ledger), not a higher pass rate. Whether it catches more errors needs tasks where the agent actually fails.

## Fixed because of these runs

| Found by the agents | Fix |
|---|---|
| Acceptance examples (`code.examples`) were ignored by mutation testing, so agents had to write duplicate tests | the contract's examples now kill mutants too |
| A wrong frozen expectation ended in `FIX`, which an agent cannot do without the user | `ESCALATE` with the reason, and the altered check is named |
| A "total per region" table needed one check per region; "exactly N items" needed a hand-written command | `calc.csv_group` and `document.list_items`; `csv_aggregate` op `invalid` counts skipped rows |
| `init` silently dropped sentences without a known verb ("Colunas, nesta ordem: …", "tem de dar exatamente …") | sentences stating something checkable are kept as requirements |
| `+1.500` (pt-BR thousands) was read as 1.5 and failed a correct claim | with no locale set, a claimed `1.500` also matches 1500 |
| Mutation testing used only the last pytest check; one narrow check made strong tests look weak | it runs the targets of every passing pytest check |
| Unclear: where the regression command goes, what to do with no user, what files the agent may write | `SKILL.md` says it in one line each |
