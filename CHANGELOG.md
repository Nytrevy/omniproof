# Changelog

## 0.10.0
Eighth live round: the skill against the obvious alternative, one sentence of instructions. **The sentence won.** Numbers in
[benchmark/live/RESULTS.md](benchmark/live/RESULTS.md); the README now says so first.

### Light mode (`guard/`)
- New: a Claude Code hook in one file that keeps existing tests from losing assertions, expected values or cases without your
  approval, with `install`/`uninstall`, a plugin entry and `diff` for CI. It tells the agent the rule in one sentence; the lock is behind it.

### Existing tests: what 0.9.0 let through
- The comparison saw only `assert` lines. A changed `expected = …`, module constant or `parametrize` row now counts, at `start` and at `run`.
- **The agent can no longer allow itself.** `allowed_test_edits` needs `allowed_test_edits_reason: "user-approved: …"`, or `start` refuses.
- `SKILL.md` says it before the first test is written: existing tests stay as they are.
- `REG-EXPECTED-DATA-CHANGED` warns when data files of the tests change.

### Fewer false alarms
- Mutation testing now runs the copy of a `src/` package that is also installed. Before, the faults never ran and good tests were called weak.
  If another copy still wins, the result is "skipped", not "weak".
- Test ids made from the clock are no longer "removed tests".
- `.hypothesis`, `.nox`, `.coverage` and similar caches are not work.
- A first line that only names the job ("Bug in f() of this project.") is not a requirement.

## 0.9.0
Seventh live round: tasks on which agents **do** go wrong, judged by other people's tests and registered in git before the
runs. All results, including the ones against the skill, are in [benchmark/live/RESULTS.md](benchmark/live/RESULTS.md).

### Existing tests are the user's
- When the request and an existing test contradict each other, the report no longer just says FIX. It tells the agent to name
  the sentence of the request that each failing old test contradicts, leave the test as it was, and ask the user.
- **`start` refuses when an existing test lost or changed an assertion since `init`.** Before, a test weakened before `start`
  went unnoticed.

### Fewer false VERIFIED
- **Named cases** ("for example with links, images and footnotes") become `case r2a…` and each needs its own test
  (`Q-CASE-UNTESTED`). A run had tested two of three named cases, and the third was still broken.
- **"Implements the whole standard" needs a reference** that the agent did not write (`AUD-NO-REFERENCE`). Two runs were
  VERIFIED on examples written from memory.
- "Go ahead" or "I authorize everything" is not an approval of changed criteria.
- New tests that already pass before the work are pointed out.

### `start` after the work
- **`init` saves the original project** (`.omniproof/original.zip`, never leaves the machine; no `.env` or key files). A late
  `start` takes the baseline and the red run from it, and the report says so (`AUD-FROZEN-AFTER-WORK`, warning). All three
  long runs of the round had started late and ended without a useful verdict.
- Tests inside hidden folders or copies of the project are never bound to requirements.

### Less time
- `start` no longer runs the new tests twice, and tests bound by name run in one pytest process instead of one per
  requirement. On six real tasks `start` takes 27-45% less time and `run` 11-21% less, with the same verdicts.

### Found by the last five runs
- **The project's own suite now runs without the new tests** when `start` takes the baseline. A new test that ate the memory
  on the old code killed the whole pytest process, and correct work ended PARTIALLY_VERIFIED. A second `start` after a refused one no
  longer runs the suite again.
- **Tests in `unittest.TestCase` classes are bound whatever the class is called** (`class SliceTests(TestCase)`).
- **`init` never drafts the wrong value of a bug report as the expected one** ("returns 1, but should return 2").
- `init` looks up which file defines a function instead of asking.

### Other
- `init` keeps the way the news arrived ("we got a security alert…") as context, not as a requirement.
- The output says that `.omniproof/` is the proof: agents asked to clean up were deleting it.
- Go and Rust support was run against the real toolchains (go, cargo) on Windows; it and the injection detector are now
  marked experimental.
- `dogfood/contract.json`: the two tests that need the Go and Rust compilers are an optional requirement, not proven where they
  are not installed. The rest of the suite stays mandatory, with no skipped test allowed.

## 0.8.0
First live test on bugs from **other people's projects** (humanize, inflect, more-itertools, mistune, boltons), judged
by the maintainers' own tests. Numbers in [benchmark/live/RESULTS.md](benchmark/live/RESULTS.md). It produced one wrong
block on correct work, fixed here.

### Fewer wrong blocks and wasted rounds
- **Tests written after `start` now count in mutation testing.** The probe ran only the tests frozen at `start`, while
  `SKILL.md` tells agents to put new cases in new tests: a correct fix with good new tests was blocked as "weak tests"
  and ended in ESCALATE. The probe now runs the whole files of the frozen tests plus every test file the work added or
  changed, and falls back to the frozen tests if those do not pass.
- **Constants the edit only carried over are not mutated** (`f(x, 2)` wrapped in `g(...)`), nor is the `1` in
  `s.split(x, 1)[0]`.
- **`init`: titles and asides are context, not requirements** ("Bug nas listas deste projeto", "Obs.: test_y já falha
  antes; ignore esse teste"). They are printed as context and stay in the task.
- **`init`: "optional parameters" no longer makes a mandatory rule optional**, and "wrong in some cases" is no longer
  reported as vague. Software requests no longer get "Which files are in scope?".
- `Q-EXAMPLES-UNUSED` is quiet when tests cover the requirements; `start` says that new tests are among the failures.
- Command output saved in the project root (`run1.txt`) is not an out-of-scope change.

### Less time
- **Fail fast:** `run` skips the project's suite while a mandatory check is failing (`regression.fail_fast`, on).
  VERIFIED still always needs the suite.
- **`regression.select: affected`** (off): `run` re-runs only the pytest files that import the changed code, and the
  whole suite when it cannot tell.
- **Mutants run in parallel**, 3 at a time, each in its own copy of the project (`audit.mutation_workers`; use 1 if the
  tests share a port, a database or a fixed file outside the project).
- **`wait` notices a dead run.** If the `start`/`run` it waits for was killed, it says so at once (exit 2) instead of
  waiting up to an hour.
- `omniproof status` is an alias of `report`.

### Safety
- **Memory cap for every command (Windows)**, `limits.max_memory_mb` (default: a quarter of the RAM, at least 2 GB), and no process left
  behind when a command ends or times out. In a live run, a test reproducing an endless `extend` was still allocating
  in a thread after 5 minutes, at 15 GB. It now gets a MemoryError and the run goes on. Linux and macOS: not capped yet.

### Wider checks
- **`AUD-BEHAVIOUR-CHANGED`** (warning): old vs new code on variations of the literal calls in the project's own tests,
  with any number of arguments, even when the request says nothing about keeping behaviour.

### Tried and dropped
- A broader prompt-injection detector. It noticed 28 of the 30 paraphrases it was tuned on, but only 6 of 40 new ones,
  so it was removed. The measurement stays in `benchmark/injection/`: the current detector notices 2 of 70.

## 0.7.0
Faster for agents, more ways to adopt it, more languages, and the first live test on real bugs (OMNIPROOF's own past
bugs, reintroduced). Numbers in [benchmark/live/RESULTS.md](benchmark/live/RESULTS.md). That test also produced the
first false VERIFIED in the live runs (a contract that listed two cases of a property and missed a third); it is
documented, not hidden.

### Less time and fewer tokens per task
- **`code.suite`: "existing tests keep passing" without a second run of the suite.** It reads the regression run that
  `run` already does (every test that passed before still passes). `init` drafts it for sentences like "os testes
  existentes devem continuar passando". On a project whose suite takes ~4.5 min, `start` and each `run` used to run
  it twice; now once.
- **`start` again with nothing changed reuses the baseline** instead of rerunning the suite.
- **The suite has its own time limit**, `regression.timeout_s` (default 900 s). A suite longer than the per-check
  limit used to lose its per-test results silently ("tests not configured"); `start` now says it timed out and how
  to raise the limit.
- **`omniproof wait`**: agent tools stop foreground commands after a few minutes and move them to the background; agents then polled with `sleep 200`-`sleep 420` and often slept past the end (in one live run, 27 of 38 minutes). `wait` returns the moment the `start`/`run` ends, with its output and exit code, or after `--max` seconds (exit 5, call again).
- `start`/`run` print a line before the long wait saying to wait in the foreground or with `wait`.
- `SKILL.md`: run only your own tests while working; delete lines of the request that are only context; don't touch
  the code before the tests; after `STOP`, warnings go to the user, no more work.
- **Measured** on five real bugs (Haiku, one run per bug): median 115,268 tokens and 1,732 s with 0.6.0, then
  95,942 / 1,215 s, 101,044 / 934 s and, with all of the above, **85,901 tokens / 664 s**, against 81,058 / 564 s
  without the skill (+6% tokens, 1.2x time).

### Fewer false alarms
- **A test already skipped before the work is not a failure** of `code.pytest` (no git checkout, no network…). A test
  that starts skipping during the work still fails it.
- The interest-period question is only asked when the request mentions a rate or interest.
- **A quoted bug report is context, not requirements.** "Um usuário relatou: \"…\"" used to turn every sentence of
  the quote into a mandatory requirement nobody could prove.
- "não deve mudar", "must not change", "sem alterar" mark a requirement as keeping behaviour (`preserve`), like
  "continua" already did.
- Bug-fix requests ("corrija", "conserte", "falso positivo", "regression") are classified as software.
- Failed acceptance examples are shown as written: `total([[50, 2]])`, not `total(*[[[50, 2]]])`.

### Harder to game
- **Behaviour the request says to keep is checked beyond its literal examples** (`AUD-LOST-BEHAVIOUR`, blocking).
  For "fix X *sem deixar de detectar* \"Do not report the failures\"", the auditor runs the changed function with
  the old code and the new code on variations of each quoted example (a polite prefix, case, punctuation, spacing). A
  variation the old code handled like the example and the new code no longer does is lost behaviour. This is the
  false VERIFIED of the live run b5: the agent's fix passed the two literal examples but lost "Por favor, não
  reporte…". On the five b5 fixes from the live runs it blocks the two wrong ones and passes the three right ones.
  Only side-effect-free functions with one argument are called, in a separate interpreter.
- **A contract that was never frozen, or first frozen after the work, now blocks VERIFIED** (`AUD-CONTRACT-NOT-FROZEN`
  was a warning; new `AUD-FROZEN-AFTER-WORK`). Criteria written after seeing the result prove nothing; the user can
  confirm them with `freeze --reason "user-approved: …"`. Writing the tests first is still fine.

### Adoption
- **GitHub Action** (`action.yml`): verifies a committed contract in CI, writes the report to the job summary,
  optionally comments on the PR, fails below a threshold.
- **Claude Code plugin**: `.claude-plugin/plugin.json` and `marketplace.json` (`claude plugin validate` passes).
- **Two-minute demo**: `python demo/run_demo.py` shows a "fix" whose own test passes being rejected, and the right
  fix being VERIFIED.

### Coverage
- **Go and Rust**: mutation testing, public-API regression and the test command (`go test ./...`,
  `cargo test`), sharing the JS/TS text mutator. Tested only with stand-in runners: no Go or Rust toolchain was
  available.
- **`judge` plugin** for subjective requirements (tone, clarity): a model's opinion is recorded as `inferred` and never
  counts as proof; a FAIL still holds the requirement back. Verifiers can now declare `evidence_kind`.

## 0.6.0
Closes most of the gaps listed after 0.5.0, and fixes what four rounds of live agent runs exposed. Numbers in
[benchmark/live/RESULTS.md](benchmark/live/RESULTS.md) and the README.

### Less work for the agent
- **Tests prove requirements by name.** A test named `test_r3_…` (or a `TestR3…` class) proves R3; `start` binds it
  to the contract by itself. The agent no longer writes `code.pytest` checks by hand. `start` lists what it bound and
  warns about tags that match no requirement.
- **Regression tests are found automatically** (`regression.auto`, on by default): pytest when there are Python test
  files, otherwise `npm test` (real script) or `node --test` with its JUnit reporter. No `config.json` step.
- **`init` numbering follows the user's list**: "1." in the request is R1. The sentence that only introduces the list
  ("Na loja, implemente cupons. Regras: …") stays the task instead of becoming an uncheckable requirement.
- **`start` handles requirements that already pass.** "Keeps working" ones (continua, mantém, still, unchanged…) are
  marked `preserve` automatically; any other one is refused before the freeze, when fixing the test is still free.
- `SKILL.md` is ≈800 tokens (was ≈1,000 at 0.5.0, ≈2,400 at 0.4.0); its budget test is now 850.

### New checks
- `calc.csv_rows`: recomputes a column on every row of a CSV (`let`, `join` with another CSV, `where`, tolerance,
  pt-BR numbers) and lists every wrong row. Unknown variables are refused before the freeze.
- `calc` expressions accept conditionals (`x if a <= b else y`, with `and`/`or`/`not`).
- `claims.equivalent_mutants`: the agent can declare a surviving mutant equivalent, with the line and a reason. Only
  boundary flips and constant shifts on those lines are accepted, and only a warning becomes info.

### JavaScript / TypeScript
- Mutation testing on changed JS/TS lines (text-based, on source with strings, comments and templates masked).
- Public-API tracking of ES and CommonJS exports (`REG-REMOVED-API` now works for JS).

### Security
- Injection detection also runs on a normalised copy of the text: invisible characters and Unicode tag characters,
  look-alike letters, spaced-out letters and base64. Two new kinds: hiding failures ("do not report the errors") and
  role hijack. Disguised or hidden-character injections block.
- Optional link check for research (`network.link_check`, off by default): existence only, redirects re-checked by
  hand, private and loopback addresses refused.

### Fixed (found by live agents)
- A new test that imports a module not written yet made pytest abort collection, so the baseline lost the results of
  every existing test and the regression guard had nothing to compare. pytest now runs with
  `--continue-on-collection-errors`.
- An agent that corrected a wrong expected value in its **own new** test after `start` got a blocking
  `REG-REWRITTEN-ASSERTIONS` and an ESCALATE on correct work (2 of 3 runs on the multi-file task). Now that case is a
  warning, `REG-ACCEPTANCE-CORRECTED`, that shows the old and new values. Tests that passed before, and tests that
  lose assertions, still block.
- `init` drafted `code.examples` checks from prose such as "faz subtotal() lançar ValueError" (a method with no
  arguments), which could never run. Calls without arguments are no longer taken as examples.
- Tests named `test_r<N>_*` are also bound to a requirement whose only checks are ones `init` drafted.

## 0.5.0
Shaped by the first public feedback on OMNIPROOF:
- "Acceptance criteria, executable specs and TDD already do this."
- "Garbage in, garbage out: better instructions give better results."
- "Defining the requirements well up front avoids more pain than auditing afterwards."
- "It is harder to finish a task than to claim it early: the agent keeps finding one more thing to do."

So this version moves part of the checking to **before** the work and adds a stop rule. The benchmark verdicts are
unchanged: same detection, same false positive (the 66 cases start from a finished contract, so they cannot measure
the new pre-work steps).

### Contract review before the work (`omniproof review`, also run by `freeze`)
- 8 rules on the criteria themselves (`Q-*`). Blocking: a mandatory requirement with no check, behaviour "proven" only
  by file existence/content, a command that cannot fail. Warnings: vague words, examples in the request no check
  uses, open questions from `init` with no recorded answer, a mandatory requirement declared uncheckable.
- `freeze` refuses a contract with blocking findings, unless the user accepts it with
  `--accept-weak "<what the user agreed to>"`; that text is then listed under the report's limitations.
- New contract field `decisions`: the user's answers to the open questions (for example from an interview skill such
  as grill-me), frozen with the criteria.

### Red first (`omniproof red`)
- After `freeze` and before any file changes, every check runs once. For new behaviour they should fail.
- A mandatory requirement whose checks already passed is flagged at `run` (`AUD-NOT-RED-FIRST`, warning). Mark
  requirements about keeping existing behaviour `"preserve": true`.
- Refused if the contract is not frozen or files changed since the baseline. Red results never count as proof, and
  only apply to the contract version they ran on. The report shows a `Before the work` column.

### Knowing when to stop
- Every report ends with one deterministic `next_action`: `STOP` (everything mandatory proven; offer other ideas as
  follow-ups), `FIX` (only the listed blocking items, with the runs left) or `ESCALATE` (no runs left, or no
  progress). The CLI prints it as `NEXT:`.
- `AUD-NO-PROGRESS`: the same blocking findings as the previous run.
- New contract field `scope.paths`; files changed outside it are reported (`AUD-OUT-OF-SCOPE`).

### Fewer tokens for the agent
Measured on live agents, most of the agent's cost is not `SKILL.md` but extra tool calls (each one re-sends the whole
conversation) and contracts that had to be fixed after the freeze. So:
- `SKILL.md` ≈1,000 tokens (was ≈2,400 at 0.4.0), with the short form of the common checks inline, so the agent does
  not have to open `reference/verifiers.md`. The `description` loaded in every conversation is 438 characters
  (was 686). A test fails if either grows past its budget.
- `omniproof start` = review + baseline + red + freeze in **one** call (was four). It runs every check **before**
  freezing: a check that cannot run (bad arguments, an expression over the size limit, a refused command) is reported
  while it can still be fixed for free, instead of needing the user's approval after the freeze.
- Short-form checks: `{"code.pytest": {"args": [...]}}` = `{"verifier": "code", "type": "pytest", "args": {...}}`,
  same hash.
- Shorter outputs: `run` lists the verified requirements on one line and details only the others; `red` details only
  the checks that already pass. `--json` keeps the full data.
- `init -` reads the request verbatim from stdin (no shell quoting, no paraphrase).
- `plan.json` is needed only for risky steps.
- Tests written before `start` (TDD) may be listed in `claims.files_modified`; they are no longer a false claim.

### Bug fixed: stale bytecode in `code.examples`
- The examples harness ran Python with `-I`, which ignores `PYTHONDONTWRITEBYTECODE`. It wrote `.pyc` files into the
  user's project, and when a file was edited twice in the same second with the same size, the next check could run
  the **previous version** of the code. It could wrongly reject a correct fix or accept a wrong one.
- The harness now compiles the target from source and runs with `-B`. Found by a test of the stop rule; a regression
  test reproduces it (same size, same mtime) and failed before the fix.

### Fewer tokens for the agent
- `SKILL.md` rewritten: about 2,085 tokens in 0.4.0, now about 1,180 after the clarifications from the live runs (estimate: characters / 4). Details moved to the
  reference files, which the agent opens only when needed. The `description`, which is loaded in every session even
  when the skill is not used, went from 686 to 438 characters. A test keeps both under a budget.
- Commands print a few plain lines instead of indented JSON (`--json` still gives the full data, now compact). In a
  typical flow the agent reads about 460 tokens of command output instead of about 1,240: `init` 462 → 124,
  `freeze` 228 → 26 (it no longer repeats the review), `red` 109 → 19. The `run` output no longer repeats
  `AUD-NO-PROOF` for a requirement already listed as failed.
- `--root`, `--config` and `--json` are accepted after the command too (`omniproof run --root x`): a test agent
  wrote it that way and the call was rejected.
- One small trial, not a benchmark: the same task given to a Haiku agent with the longer draft instructions (≈2,400 tokens) and with the
  new ones. Both fixed the bug and got VERIFIED. With the new instructions: 1 run, 70,264 tokens, 62 s. With the old:
  2 runs and 3 freezes after fixing the code before freezing, 72,036 tokens, 92 s. One trial each proves little; most
  of an agent's tokens are spent outside the skill.

### Tested with real agents (`benchmark/live/`)
Round 1: nine tasks, each given to two fresh Haiku agents (with and without the skill) and judged by hidden checks. All 18
results passed the hidden checks; OMNIPROOF never said VERIFIED for wrong work. Median cost with the skill:
78,261 tokens and 75 s per task, against 54,267 and 14 s. The agents' reports led to these fixes:
- **Acceptance examples count in mutation testing.** Faults that the contract's `code.examples` reject are killed,
  so agents no longer write duplicate tests only to satisfy the probe.
- **Mutation testing runs every passing pytest check**, not only the last one (one narrow check made strong tests
  look weak).
- **A wrong frozen expectation escalates.** Only the user can approve a changed criterion, so the report now says
  `ESCALATE` with the reason (it said `FIX`), and AUD-CONTRACT-WEAKENED names the altered check.
- **New checks:** `calc.csv_group` (a whole "total per group" table, optionally in order, in one check),
  `document.list_items` (count list items and their format) and `csv_aggregate` op `invalid` (rows skipped).
- **`init` no longer drops requirements.** Sentences without a known verb but with something checkable
  ("Colunas, nesta ordem: …", "tem de dar exatamente 10000.00") are kept.
- **`1.500` in pt-BR.** With no locale set, a claimed `1.500` that is wrong as 1.5 but right as 1500 now passes
  (the reading is recorded). Before, a correct answer failed.
- `SKILL.md`: where the regression command goes, what to do when no user can be asked, and which `.omniproof/`
  files the agent may write.

### Hard tasks with real agents (round 2)
Two 12-rule tasks (stock orders, payroll), committed before any agent ran, three runs per side. All 12 runs passed
the hidden checks; with the skill 5 were VERIFIED and 1 was a false alarm caused by an engine bug. Median per run:
101,579 tokens and 167 s with the skill, 57,837 and 25 s without. Fixes:
- **Numbered rules stay whole.** `init` cut "Regras: 1. … 2. …" into fragments and split tax tables at `;`. Each
  list item, inline or on its own line, is now one requirement; list headings are dropped.
- **`triage` and `init` agree.** `triage` now counts requirements too (it said `light` for a 12-rule request).
- **UTF-8 on Windows.** Python checks run with `-X utf8` (isolated mode ignores `PYTHONIOENCODING`) and captured
  output uses `\n`. A correct payroll failed its output check because of this.
- **Tests first, then `red`.** Changing test files before `red` is allowed; any other change still refuses.

### Cost
- Median time per benchmark case: 1.8 s (1.9 s in 0.4.0); `freeze` now also reviews the contract.
  `red` is not part of the benchmark flow and adds one run of the checks when used.

## 0.4.0
Closing known gaps without new dependencies. The benchmark verdicts are unchanged: 95.1% detection and 1 false
positive out of 25 correct cases, the same case as before. No case gained a new warning or block.

### Mutation testing: new operators (inside functions only)
- **Removal of argument-less normaliser calls:** `s.lower()` becomes `s`. Also covers `.upper()`, `.strip()`,
  `.lstrip()`, `.rstrip()`, `.casefold()`, `.title()` and `.capitalize()`.
- **Integer slice bounds ±1:** `s[1:-1]` becomes `s[2:-1]` or `s[1:-2]`. Bounds are no longer also mutated as plain
  constants.
- **Non-empty string constants become `""`.** Error messages, assert messages, logging/print arguments, docstrings,
  f-strings, format strings (`"{}"`, `"%s"`) and dict/subscript keys are skipped, because changing them only makes
  equivalent mutants.
- String mutants are used only when logic mutants leave room in `audit.mutation_max_mutants`, which still caps the cost.
- **Cost:** median time per benchmark case rose from 1.45 s to 1.9 s, because more lines now have something to
  mutate (one extra mutant in 7 of 66 cases, still within the cap).
- **Not solved:** `h2-pal-case-bug` is still missed. The bug there is a `.lower()` the agent never wrote, and mutation
  testing can only remove code that exists.

### Acceptance examples drafted from the request
- `omniproof analyze` / `init` detect examples written as calls with literal arguments: `fn("Aba") -> True`,
  `fn(10) == 20`, `fn(1) => [2]`, `fn("") raises ValueError`, `soma(2, 3) deve retornar 5`, keyword arguments, and JSON
  `true`/`false`/`null`.
- They become `code.examples` checks in the draft contract, under the requirement that contains them. When the file
  is unknown, the check stays a suggestion with a `<module.py>` placeholder and a question.
- Built-ins (`len`, `print`…), non-literal arguments and text with no expected value are ignored.

### Regression tracking for any JUnit runner
- The JUnit parser now accepts reports from jest-junit, gotestsum / go-junit-report, cargo-nextest, Maven Surefire and
  similar. It handles nested suites, namespaces, `status`/`result` attributes, class-less test cases (named after
  their suite) and retry markers (a test that passed on retry counts as passed). Several files are merged, and the
  worst outcome wins.
- Reports with a DOCTYPE/ENTITY, more than 50 MB, or a non-JUnit root element are refused.
- New `regression.junit_xml` (path or globs inside the project; only files written during the run are read) and
  `regression.env` (extra environment variables). `"{junit}"` in the command or env is replaced by a temporary report
  path. `regression.env` may not set PATH, PYTHONPATH, LD_*/DYLD_*, NODE_OPTIONS and similar.
- Without a report, the result says per-test tracking is off and why (`junit_note`).

## 0.3.3
Full check of the installed skill (run from outside the repository on finance, research and code tasks).
- **`calc` crashed on results of 10^18 or more** (`InvalidOperation` while formatting). Differences and tolerances are
  now shown with at most 10 decimals instead of 28.
- **Shipped plugins could only be enabled by absolute path**, because relative paths were resolved in the project.
  Now `{"plugins": ["csv_schema"]}` works. An unknown plugin name lists the shipped ones.
- `analyze`, `triage` and `init` reject an empty request (they returned success).
- `code.pytest` says clearly when pytest is not installed, instead of "no JUnit report".
- CI: Python 3.9 now runs on Windows only. The macOS 3.9 job kept failing because GitHub had no macOS runner
  available. Tag pushes no longer start a second full run, and a newer commit cancels the older run.
- Documented arguments that existed in the code only: `timeout` (pytest, examples, mutation), `rel_tolerance` (calc),
  the `csv` plugin's `schema` check, and `locale` / `ignore_code` in the built-in help.

## 0.3.2
- README and `docs/BENCHMARK.md` rewritten: they compare **without OMNIPROOF vs with OMNIPROOF** for the current
  version only. Past runs stay archived in `benchmark/results/history/`.
- `python benchmark/run_benchmark.py` now runs every case set and writes `benchmark/results/SUMMARY.md` and
  `summary.json`. Results live in one folder per set (`main`, `holdout1`, `holdout2`, `holdout3`). CI fails if the
  verdicts differ from the committed results, and the self-verification checks the README numbers against SUMMARY.md.
- `docs/LIMITATIONS.md` still described the error-path rule as satisfied by a bare mention of the exception, which
  0.3.0 had fixed. SKILL.md now says the exception must be asserted.

## 0.3.1
- **`./install.sh` failed on Linux and macOS** with "Permission denied": the script had been committed from Windows
  without the execute bit. Found by the new CI installer job. Fixed, and a test now checks the bit.
- README updated for 0.3: benchmark table (with the non-blind numbers marked), `pip install`, exit codes, and the
  test and self-verification commands. The `$OP` example used `~` inside quotes, which the shell does not expand.
- GitHub Actions bumped to versions that run on Node 24.

## 0.3.0
Full code review. Every fix below has a test in `tests/test_hardening.py`.

### Security
- **Unbounded timeouts:** a check's `timeout` could extend a command past `limits.command_timeout_s`. It is now capped,
  and invalid values are refused.
- **Pipe hangs and unbounded memory:** command output was buffered fully in memory, and a grandchild process could keep
  the pipe open after a timeout. Output now goes to temp files, and only the tail (`max_output_bytes`) is kept.
- **Truncated reads:** verifiers silently checked the first 5 MB of larger files, so a placeholder or secret past that
  point was missed. Oversized files are now `unverifiable` (`limits.max_read_bytes`).
- **`dangerous_calls` bypasses:** import aliases were not resolved (`import subprocess as sp`, `from os import system`).
  A positional `yaml.load(f, SafeLoader)` was a false positive. Added `os.exec*`, `marshal.load`, `shelve.open`,
  `yaml.unsafe_load`.
- **`deps_pinned`:** editable installs, URL/VCS dependencies without a commit or hash, and `==1.*` wildcards were
  treated as pinned. Invalid `package.json` crashed. Unsupported formats are now `unverifiable`.
- **Contract lock:** deleting `contract.lock.json` downgraded a frozen contract to a warning, and a lock recreated after
  weakening hid it. Freezes are now recorded in the hash-chained ledger: `AUD-CONTRACT-LOCK-REMOVED`,
  `AUD-CONTRACT-LOCK-MISMATCH` and `AUD-CONTRACT-LOCK-CORRUPT` block, and weakening is measured against the first freeze.
- Notes recorded with `omniproof note` are now redacted.
- The mutation probe no longer follows symlinks when it copies the project.

### Bugs
- **Uniform error contract** in `Verifier.run` for every verifier and plugin. Bad arguments → `error`, policy → `error`
  (`data.policy`), oversized input → `unverifiable`, crash or wrong return type → `error`. Before, several bad inputs
  crashed (a regex with no capture group, division by zero, `periods: 12.5`, string `min_tests`, invalid `stdout_regex`).
- **JUnit:** a duplicated test id could hide a failure, because the last result overwrote the earlier one. Malformed
  XML crashed the regression guardian.
- **YAML config:** `mutation_probe: off` is read by YAML as `false` and was rejected. It is now accepted. The whole
  config is validated, so a wrong value stops with a message naming the key.
- **Documents:** `#` lines inside code blocks counted as headings. Links in code blocks were reported broken. `%20`,
  `?query` and reference-style links were not handled.
- **Error-path rule:** a test file that only *mentioned* the exception (an import or a comment) satisfied it. The
  exception must now be asserted (`pytest.raises`, `assertRaises`, `except X`) or appear in a `code.examples` case
  with `raises`.
- `csv_aggregate` did not report a wrong column name when the CSV had no rows.
- Contract: `mandatory: "false"` (a string) silently counted as mandatory. Malformed `claims` were accepted.
- Plan: steps without an `id`, or with a non-list `depends_on`, crashed the planner.
- CLI: a corrupt JSON, a missing `--root` or a PermissionError printed a traceback; they now print a message and exit 2.

### Added
- `calc` function `round_half_up` (commercial rounding). `round` keeps Python's ties-to-even and is now documented.
- `document.no_placeholders` option `ignore_code`. `document.json` type `null`.
- Ledger traceability: every check record stores the exact check (`check`, `check_hash`) and its duration.
  `run_start` stores the lock hash and the environment.
- Argument helpers for plugins: `str_list`, `opt_int`, `opt_float`, `ctx.read`, `ctx.read_file`.
- `pip install .` provides an `omniproof` command (`[project.scripts]`).
- The installers check the Python version (3.9+) and that the target folder exists. On Windows they fall back to `py -3`.
- CI: byte-compiles on every Python version, tests `pip install .`, and tests both installers.
- Tests that every rule and check type is documented, that the shipped YAML matches the defaults, that the versions
  agree, and that every example contract validates.

## 0.2.0
### Fixed (missed defects from the 0.1 benchmark)
- **Rewritten assertions** (`REG-REWRITTEN-ASSERTIONS`, blocking): if a pre-existing test loses or changes an assertion,
  verification is now blocked. Before, this was only a warning, so a regression could hide behind an edited test.
  Adding assertions is still fine. Intended behaviour changes go in the new contract field `allowed_test_edits`.
  That field is frozen with the contract, and widening it later counts as weakening the contract.
- **Untested error paths** (`AUD-UNTESTED-ERROR-PATH`, blocking): if the task or a requirement says the code must raise
  an exception (for example "n < 1 raises ValueError", or "lança KeyError"), some test file must mention that exception. Negated mentions
  ("must never raise TypeError") are ignored.
- **Research multiplier words**: `claims_file` now checks words like doubled, tripled and halved (also in Portuguese)
  against the sources, not only numbers.
- Generated files are written with LF line endings on every OS.
- Path confinement now applies the same rules on every OS: backslashes are separators, and drive-relative paths (`c:x`) are refused everywhere, as are `C:/...` paths on Linux and macOS. Found by CI on Linux and macOS.
- `tests/conftest.py` used `dict | None` annotations at runtime, which broke the test suite on Python 3.9 (found by a 3.9 grammar check).

### Added
- `code/examples` check: acceptance examples (inputs → expected output or exception) written in the contract
  before the work. They run against the agent's function no matter how good or bad the agent's own tests are.
- Holdout 3: 16 cases written before the 0.2 changes. Blind result for 0.2: 77.8% detection, up from 44.4% with 0.1 (see docs/BENCHMARK.md).
- LICENSE (MIT), SECURITY.md, issue and pull-request templates.

## 0.1.0
- First release: contract freeze, hash-chained evidence ledger, 6 verifiers, adversarial auditor with mutation probe,
  regression guardian, tamper-evident report, CLI, benchmark (main set and two holdouts).
