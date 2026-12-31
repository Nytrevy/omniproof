# Changelog

## 0.5.5
### Added
- **The engine can be published to PyPI as `omniproof-skill`;** the command stays `omniproof`. The similarly named `omni-proof` on PyPI is not ours. How: [docs/PUBLISHING.md](docs/PUBLISHING.md).

## 0.5.4
### Fixed
- **The light mode's PowerShell hook no longer depends on how the plugin's folder is quoted.** With Claude Code 2.1.353 it did start from a folder with a space (`C:\Users\Joao Silva\...`), because Claude Code hands the
  folder over as a variable. Pasted in as text, the path would have been cut at the space. The hook now reads the folder from the environment, and tests start it from folders with spaces, an apostrophe, parentheses and
  `&`, in `sh` and in PowerShell.

## 0.5.3
**We ran the third live round. Asking first helps Claude Haiku again, and two free sentences do it as well as the skill, so the README now recommends the sentences first.** `SKILL.md` did not change.

### Measured
- **96 new tasks of 35 projects** (Python libraries, HTTP services, stateful code, JS/TS), with a user who answers only part of the questions. Hidden tests failing on Haiku: 28.4% with nothing, 20.5% with the two
  sentences, 19.7% with the skill. Both beat nothing (p = 0.007 and 0.01); they do not differ from each other (p = 0.77), and the skill costs 1.39 times as much as the sentences.
- **Claude Sonnet, 40 tasks: no measurable gain** (18.8% against 17.2%, p = 0.75).
- **The reminder line works on both models:** 11 of 12 real requests on Haiku and 12 of 12 on Sonnet, no trivial one; without it 0 and 1. The line in `CLAUDE.md` does as well as the plugin's hook.
- The longer `SKILL.md` was tried once more and was no better. Rules, limits, what went wrong on the way and every run: [benchmark/live/r12/README.md](benchmark/live/r12/README.md).

### Fixed
- **The light mode took documentation for tests:** pages such as `docs/oauth2/specs/rfc8628.rst` counted as expected data because of the folder's name. Expected output inside a test folder still counts.
- The scripts of round 12 install everything that the axios and ws tests need, and check that a project's `CLAUDE.md` really reaches Claude before they measure it.
- **The scripts of round 12 no longer let a project's tests open pages in your browser.** The tests of h3 opened ten tabs per run on Windows.

## 0.5.2
**The skill installs without Python and for other agents too. Its text did not change: we wrote a new one, measured it, and it did not pass.**

### Changed
- **The installers no longer need Python.** Only proof mode does; without Python 3.9+ they install the skill and say so.

### Added
- **`--skill-only` / `-SkillOnly`** installs `SKILL.md` alone.
- **`--target claude|agents|cursor|gemini`** (`-Target`) for Codex, Gemini CLI, Antigravity and Cursor. The folders follow their documentation; use by those agents was not measured.
- **The plan of a third live round, registered before any run:** a user who answers only part of the questions, HTTP services, stateful code and JS/TS as well as Python libraries, Claude Sonnet
  as well as Haiku, and a price limit against the two free sentences. Tasks, scripts and a free rehearsal are in [benchmark/live/r12/](benchmark/live/r12/README.md). It has not been run.
- `tools/sync_guard.py`: `guard/guard.py` is the source, the copy inside the skill is generated, and CI checks it.

### Measured
- **A second round for the skill: 60 new tasks, same method.** Hidden tests failing: 18.6% without the skill, 13.2% with it. The direction is that of 0.5.1, but smaller, and alone it could be
  chance (p = 0.20). Both rounds together, 115 tasks: 22.0% against 9.7% (p = 0.0002). The README now shows these numbers.
- **A longer `SKILL.md` was not adopted.** It confirmed unclear replies, turned what the user adds into tests and covered UI, APIs and state. It failed as often as the current text (13.2%), at 1.04 times
  the cost, and missed the rule registered before the runs. Text and result: [benchmark/live/ask2/README.md](benchmark/live/ask2/README.md).

### Fixed
- **The count of old tests broken in round 11 was too high.** The judge had counted tests that the maintainers rewrote in the same change. Recounted, an old test broke in 3 of 115 tasks without the
  skill and in 3 with it (first draft: 7 and 7). No other number and no decision changes.
- **The light mode did not start on Windows without Git Bash:** its hook was a syntax error in PowerShell. The command is now valid in both shells; tests run it in both.

## 0.5.1
**The skill now asks before the work instead of checking after it, and that makes the work right more often.** On 55 real changes no earlier version had
seen, hidden tests failing fell from 25.7% to 5.9% (p = 0.0001) and fully right tasks rose from 34 to 46, at about 1.5 times the cost. The user was
simulated. Method, limits and every run: [benchmark/live/ask/README.md](benchmark/live/ask/README.md).

### Changed
- **`SKILL.md` is new.** The agent reads the code, sends one short message with the names and up to 8 `call -> result` lines it had to guess, and turns the
  corrected lines into tests. About 490 tokens, down from 850.
- **The earlier flow is now proof mode** (`reference/proof.md`), unchanged and loaded only when the user asks for proof or being wrong is expensive. No command,
  contract format or report changed.
- **The plugin says one line at session start,** and the installers print it for your `CLAUDE.md`. Without it Claude did not use the skill on its own (0 of 6 real
  requests, Haiku and Sonnet); with the plugin it did in 6 of 6 (Haiku) and with the same line as a hook in 4 of 6 (Sonnet), never on trivial edits.
- The README is shorter; proof mode and the light mode have their own pages: [docs/PROOF_MODE.md](docs/PROOF_MODE.md) and [guard/README.md](guard/README.md).

### Measured and not adopted
- **A second agent that checks the finished work** showed no measurable benefit on 22 unseen tasks (p = 0.75) at 2.3 times the cost (round 9).
- **The new skill in one sentence does as well as the skill** (p = 0.58), so the README gives you the sentence too.

### Fixed
- Self-verification no longer fails on Linux because of two Windows-only tests; the macOS CI job runs on Intel machines, which are available.

## 0.5.0
The largest release so far, shaped by public feedback and by eight rounds of live runs with real agents. All results, including the
ones against the skill, are in [benchmark/live/RESULTS.md](benchmark/live/RESULTS.md); the details of each step are in
[docs/DEVELOPMENT_LOG.md](docs/DEVELOPMENT_LOG.md).

### Existing tests stay yours
- **One sentence of instructions is enough to keep agents from rewriting your tests.** It did as well as the light mode and better than an
  earlier build of the skill, for no measurable cost. The README starts with it.
- **Light mode (`guard/`):** a Claude Code hook in one file that enforces it, with approval per file and `diff` for CI.
- The full skill refuses at `start` and blocks at `run` when an existing test loses an assertion, an expected value, a `parametrize` row or
  itself. `allowed_test_edits` needs the user's words.

### Before the work
- `init` turns the request into requirements R1…Rn, drafts checks from its examples and rules, and saves the original project.
- `start` replaces four commands: it binds tests named `test_r<N>_*`, reviews the contract, takes the baseline, checks that every new
  test fails first, and freezes.
- `run` ends with one instruction: `STOP`, `FIX` (only these items) or `ESCALATE`. `wait` returns when a long run ends.

### Checks
- New: `calc.csv_rows`, `calc.csv_group`, `document.list_items`, an optional link check and an optional `judge` plugin whose
  opinion never counts as proof.
- New audit rules, among them lost behaviour (`AUD-LOST-BEHAVIOUR`), named cases without a test (`Q-CASE-UNTESTED`) and a whole
  standard claimed without a reference (`AUD-NO-REFERENCE`).
- Mutation testing for JavaScript/TypeScript, Go and Rust (the last two experimental), several faults at a time, and a memory cap on Windows.

### Use it elsewhere
- A GitHub Action, Claude Code plugins for the skill and the light mode, and a two-minute demo.

### Fixed in the last review
- `guard diff main` no longer blames a branch for tests that `main` gained meanwhile.
- After a "no", a later harmless edit to the same file is not taken as a "yes".
- A `git checkout` that destroys uncommitted tests is reported.
- Unskipping a test, type hints and imports over several lines are not losses; files git ignores are not tests.
- `guard allow` accepts file names with spaces.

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
