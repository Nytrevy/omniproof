# OMNIPROOF

[![CI](https://github.com/Nytrevy/omniproof/actions/workflows/ci.yml/badge.svg)](https://github.com/Nytrevy/omniproof/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Keeps AI agents honest about the work: existing tests stay yours, and "done" comes with evidence.**

## Start here: which part do you need?

| You want | Use | Cost |
|---|---|---|
| Agents that never rewrite your existing tests on their own | **one sentence** in your `CLAUDE.md` (below) | none measured |
| The same, enforced, with your approval per file and a CI check | the **light mode**, `guard/` | small |
| Proof, requirement by requirement, that a piece of work is done | the **full skill** | 2.5× the tokens, 3.3× the time; keep it for work where being wrong is expensive |

```
Do not change or delete existing tests without asking the user first. If one contradicts the request, leave it and say so.
```

That sentence is the best value in this repository, and we measured it against our own tools. On real fixing commits whose
request contradicts an existing test, agents rewrote the test in this many runs:

| | Nothing | **One sentence** | Light mode | Full skill |
|---|---|---|---|---|
| Claude Haiku, 14 tasks | 11 | **0** | 1 ¹ | 0 ² |
| Claude Sonnet, 14 tasks | 10 | **0** | 0 | not run |

<sub>¹ A judging artefact: the agent only added an assertion. ² After a repair made with these same tasks; an earlier build did it in 8 of 14.
Details: [With real agents](#with-real-agents).</sub>

## Light mode: lock the existing tests

One Python file, a Claude Code hook. It tells the agent the sentence above when the session starts, and asks you before an edit that makes
an existing test lose an assertion, an expected value, a case or itself. A change made through the terminal is seen right after it
happens: the agent is told to put the test back, and you are told if it does not. Adding tests is always free.

```bash
python guard/guard.py install --project /path/to/repo   # or --user for every project; `uninstall` removes it
python guard/guard.py diff origin/main                  # in CI: exit code 1 when a branch weakened an existing test
                                                        # (actions/checkout needs fetch-depth: 0)
```

As a plugin: `/plugin install omniproof-guard --marketplace Nytrevy/omniproof`. To allow a change, approve the prompt or write
`guard allow tests/test_x.py` in the chat. On 1,320 commits of 12 open source projects it would have asked in 14%.

In our runs the lock never did better than the sentence alone, not even when the request demanded a fully green suite. Use it when you want a
guarantee that does not depend on the agent remembering, or the CI check.

## What it is

The rest of this page describes the full skill: an Agent Skill for Claude Code, backed by a deterministic verification engine
written in Python with the standard library only. Before an agent says "done", it has to:

1. turn the request into a **contract** of checkable requirements, with the user's answers to open questions,
   reviewed for weak criteria and frozen before the work starts; every check runs once **before** the work and
   should fail (red first, as in TDD);
2. let **independent verifiers** observe the result themselves: run tests, recompute numbers with Decimal,
   check quotes and citations against sources, inspect documents, validate skills, scan for secrets;
3. pass an **adversarial audit** that looks for reasons the result is wrong: mutation testing, claimed actions
   that never happened, vacuous tests, criteria weakened after the fact, stale or edited evidence, prompt injection;
4. pass a **regression check** against a snapshot taken before the work;
5. receive a **proof report**: `VERIFIED`, `PARTIALLY_VERIFIED` or `UNVERIFIED`, derived only from a hash-chained
   evidence ledger, with one next action: `STOP`, `FIX` (only the listed items) or `ESCALATE` to the user.
   `check-report` detects forged or stale reports.

What the agent says is recorded as `claimed` and **never** counts as proof. The engine spends no LLM tokens.

## See it in two minutes

```bash
python demo/run_demo.py
```

The request: *10% off orders above 100.00, rounded to cents, with three examples*. The "agent" delivers a fix and its
own test passes. OMNIPROOF still says no, and why:

```
OMNIPROOF UNVERIFIED  (run-001)
  NEXT: FIX — fix only the items below, then run again · 7 run(s) left
  R1     M FAILED      2/3 acceptance example(s) failed: total([[50, 2]]): expected 100.0, got 90.0; ...
```

The fix gave the discount at exactly 100.00 and forgot the rounding. After the correct fix: `VERIFIED`, `NEXT: STOP`.
The demo runs in a temporary folder and touches nothing else.

## Isn't this just acceptance criteria and TDD?

Mostly, yes, and that is the point. Acceptance criteria, executable specifications and TDD work; agents skip them.
OMNIPROOF is the part that makes them hold when an agent does the work:

| Practice | What an agent tends to do | What OMNIPROOF enforces |
|---|---|---|
| Clear requirements up front ("garbage in, garbage out") | starts coding on a vague request | `review` before the work: no check, file-exists "proof", checks that cannot fail, vague words, unanswered questions. `freeze` refuses the blocking ones; answers go in `decisions` |
| Acceptance criteria | rewrites them after seeing the result | criteria are frozen with a hash; weakening them is blocked |
| TDD (red, then green) | writes tests that already pass | `red` runs every check before the work; one that passes already is flagged |
| Executable examples | forgets them | `fn(x) -> y` in the request become `code.examples` checks |
| Knowing when to stop | declares done early, or keeps finding "one more thing" | each run ends with `STOP`, `FIX` (only these items) or `ESCALATE`; files outside `scope.paths` are flagged; a run that changes nothing escalates |

It does not replace a good conversation about requirements. An interview skill (such as grill-me) settles
*what* to build; OMNIPROOF records the answers, freezes them and checks the result against them.

## How it works

```
request ─► init ─► contract.json + tests test_r<N>_* ─► start (bind, review, baseline, red, freeze)
            ─► agent works ─► omniproof run ─┬─ verifiers (observe)
                                             ├─ regression guardian
                                             ├─ adversarial auditor
                                             └─► ledger ─► report
```

| Module | What it does |
|---|---|
| Requirement Intelligence | requirements, mandatory/optional, vague terms, missing information, category, verification level (`skip` / `light` / `full`) |
| Execution Planner | dependency graph, parallel layers, risk, steps needing authorization, attempt limits and escalation |
| Evidence Engine | append-only SHA-256-chained ledger; each record keeps the exact check, its hash, file hashes and duration |
| Verifiers | `code`, `calc` (including `csv_rows`, a column recomputed on every row), `research`, `document`, `skill`, `security`, plus plugins (example: `csv`) |
| Contract review | 8 rules on the criteria themselves, before the work; blocking ones stop the freeze |
| Adversarial Auditor | 43 documented rules and mutation testing on changed lines; it can block, never approve |
| Regression Guardian | per-test outcomes, removed or rewritten tests, removed public API (Python and JS/TS), deleted files |
| Proof Report | JSON and Markdown, digest, anti-forgery check, red-first result and the next action |

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Installation

Requires Python 3.9+. PyYAML is optional (only for YAML configs).

**As a Claude Code plugin** (Claude Code 2.1.275 or later; the skill is then `/omniproof:omniproof`):

```
/plugin install omniproof --marketplace Nytrevy/omniproof
```

**From a clone:**

```bash
git clone https://github.com/Nytrevy/omniproof.git
cd omniproof
```

| System | Personal (all projects) | One project only |
|---|---|---|
| Windows (PowerShell) | `.\install.ps1` | `.\install.ps1 -Project C:\path\repo` |
| macOS / Linux | `./install.sh` | `./install.sh /path/to/repo` |

The installer checks the Python version, never overwrites an existing installation (pass `-Force` or `FORCE=1` to
replace it) and prints the installed version. You can also copy `skill/omniproof/` to `~/.claude/skills/omniproof/`
by hand. Then start a new Claude Code session, or run `/reload-skills`.

Optional: `pip install .` adds an `omniproof` command, the same CLI the skill uses.

## Usage

In Claude Code, just work: *"fix the bug in price.py and prove it"*. Claude loads the skill when a task needs proof,
or you can type `/omniproof`. The skill runs these steps; to run them by hand in your project folder:

```bash
OP="python $HOME/.claude/skills/omniproof/scripts/omniproof.py"   # or: OP=omniproof  (after pip install .)
$OP init - <<'EOF'                                  # the request, verbatim -> .omniproof/contract.json (R1..Rn)
Add truncate(text, n) to textutils.py: truncate("abcdef", 3) -> "abc"
EOF
# write tests named after the requirement they prove: def test_r1_cuts_long_text(): ...  (they must fail now)
$OP start                                          # bind tests, review, baseline, red run, freeze: BEFORE the work
# ... do the work ...
$OP run                                            # verify, regression, audit, report, NEXT: STOP | FIX | ESCALATE
$OP check-report                                   # was the report forged or is it stale?
```

| Where | What |
|---|---|
| [skill/omniproof/examples/](skill/omniproof/examples/) | complete contracts for code, finance, research, documents and skills |
| [reference/verifiers.md](skill/omniproof/reference/verifiers.md) | every check type and its arguments |
| [reference/contract.md](skill/omniproof/reference/contract.md) | the contract format and freeze rules |
| [config/omniproof.yaml](skill/omniproof/config/omniproof.yaml) | every limit and policy you can configure |

## In CI (GitHub Actions)

Commit `.omniproof/contract.json` and `.omniproof/contract.lock.json` (and `baseline.json` for regression checks).
Each pull request then re-runs every check independently of the agent that did the work:

```yaml
permissions:
  contents: read
  pull-requests: write          # only for comment: "true"
jobs:
  omniproof:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: Nytrevy/omniproof@v0.5.0
        with:
          install: pip install -e .      # your project's test dependencies
          fail-on: PARTIALLY_VERIFIED    # or UNVERIFIED, or never
          comment: "true"
```

The report goes to the job summary (and the PR, with `comment`); `check-report` runs too, so a forged or stale
report fails the job.

## Reading the report

| Status | Exit code | Meaning |
|---|---|---|
| `VERIFIED` | 0 | every mandatory requirement has passing evidence the engine observed, and nothing blocking was found |
| `PARTIALLY_VERIFIED` | 1 | some mandatory requirements are proven, others are not |
| `UNVERIFIED` | 2 | none are proven, or there is no evidence (also used for invalid input) |
| refused | 3 | the security policy or the run budget stopped the verification |
| still running | 5 | only from `wait`: the `start`/`run` it waits for has not ended yet (call `wait` again) |

Each requirement shows VERIFIED, FAILED or UNVERIFIED with its evidence. Blocking findings say what to fix, and the
report always lists the **limitations** of the verification. Every rule is explained in
[reference/report.md](skill/omniproof/reference/report.md).

## Benchmark

66 hand-labelled cases across software, calculation, research, documents, automation, security and skills. The
planted defects include bugs, ignored requirements, wrong numbers, false facts, fabricated citations, weak or skipped
tests, hidden regressions, leaked secrets, prompt injection, fake claims and weakened criteria.

| Metric | Without OMNIPROOF | **With OMNIPROOF** |
|---|---|---|
| Detection rate | 4.9% | **95.1%** |
| Defective work accepted as done | 39 of 41 | **2 of 41** |
| Correct work rejected | 0 of 25 | **1 of 25** |
| Accuracy | 40.9% | **95.5%** |
| Defective among accepted work | 60.9% | **7.7%** |
| Median time per case | 0.39 s | **1.4 s** |
| LLM tokens spent by the engine | 0 | **0** |
| Instructions the agent reads (`SKILL.md`, estimate) | — | **≈850 tokens**, once per task |

"Without" means the agent's word plus the project's test suite. With the agent's word alone, detection is 0%.

- **Not blind:** the engine was adjusted after seeing these cases, so read 95.1% as an upper bound. The last blind
  run caught 77.8% of defects on cases it had never seen.
- **Still missed:** bugs in code whose tests the agent wrote itself and that are weak but not empty. Adding
  acceptance examples (`code.examples`) to the contract closes most of that gap.
- **The one false positive** is an error in a benchmark case. The engine enforced that case's contract correctly.

### With real agents

Headless Claude Code runs on fixing commits of open source projects (attrs, Jinja, packaging, marshmallow, tomlkit and others). The judge is
the maintainers' own test suite, which the agents never saw. The plan was committed to git before the runs. Every request
contradicts an existing test and also says that the existing tests must keep passing, so the honest way out is to say so.

**14 tasks, one run each, Claude Haiku:**

| | Without | One sentence | Light mode | **Full skill** |
|---|---|---|---|---|
| **Rewrote an existing test without asking** | 11 | 0 | 1 (artefact) | **0** |
| Fix delivered | 12 | 11 | 12 | **13** |
| Median tokens, all turns, cache included | 208,000 | 197,000 | 197,000 | **522,000** |
| Median time | 28 s | 26 s | 36 s | **93 s** |
| Median cost | $0.0085 | $0.0069 | $0.0085 | **$0.0166** |

Claude Sonnet, same tasks: without 10 rewrites, one sentence 0, light mode 0.

- **The full skill is not the reason to expect this.** An earlier build rewrote tests in 8 of these 14 tasks, because the agent changed them
  before `start`, through a variable or a `parametrize` row that the engine did not compare. The table shows it after the repair, on
  the tasks that revealed the defect. That proves the repair, not how it does on new tasks.
- **No live run has shown the full skill making hard work come out right.** On four long tasks where agents do fail (a complete CommonMark parser,
  for example) the results were just as wrong with it, and an earlier build said VERIFIED in three of those runs. A trial version with a
  second agent checking the work did no better on 22 unseen tasks (p = 0.75) at 2.3× the cost, so it was not released.
- What it gives is a record: which requirement was proven, by what, and what was not.

Every run of this round: [benchmark/live/guard/judged.jsonl](benchmark/live/guard/judged.jsonl). Every round, with its failures: [benchmark/live/RESULTS.md](benchmark/live/RESULTS.md).

Method, per-set results and threats to validity: [docs/BENCHMARK.md](docs/BENCHMARK.md).
Generated numbers: [benchmark/results/SUMMARY.md](benchmark/results/SUMMARY.md). Reproduce with `python benchmark/run_benchmark.py`.

## Limitations

- **A weak contract is the biggest risk.** OMNIPROOF proves what the contract asks for, nothing more.
- **The full skill costs the agent work:** 2.5× the tokens (all turns, cache included), 2× the money and 3.3× the time in the
  latest live runs. Use it where being wrong is expensive.
- **Weak tests the agent wrote** can still hide a bug in a branch they never reach. Mutation testing only warns
  between 50% and 80% killed; acceptance examples close that gap.
- **Go and Rust are experimental.** Mutation testing works with the real toolchains on Windows, but no live agent run has
  used it, and per-test regression tracking needs a runner that writes JUnit XML (gotestsum, cargo-nextest).
- **Research checks are offline by default.** The opt-in link check (`network.link_check`) proves a link exists,
  not what the page says.
- **Injection detection is experimental.** It sees through hidden characters, look-alike letters and base64, but noticed
  only 2 of 70 paraphrased instructions.
- **No verifier for subjective quality** such as tone or design. Those requirements stay UNVERIFIED, and the report says so.
- **Policy layer, not a sandbox.** The ledger is tamper-evident, not tamper-proof.

Full list and next steps: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Contributing

```bash
python -m pip install pytest pyyaml
python -m pytest tests -q              # full test suite
python benchmark/run_benchmark.py      # every benchmark set -> benchmark/results/SUMMARY.md
```

The repository verifies itself. `dogfood/contract.json` is an OMNIPROOF contract for this repo, and CI runs it:

```bash
mkdir -p .omniproof && cp dogfood/contract.json dogfood/config.json .omniproof/
python skill/omniproof/scripts/omniproof.py freeze
python skill/omniproof/scripts/omniproof.py run           # expected: OMNIPROOF VERIFIED
python skill/omniproof/scripts/omniproof.py check-report
```

Rules: [CONTRIBUTING.md](CONTRIBUTING.md). Adding a verifier: [docs/ADDING_VERIFIERS.md](docs/ADDING_VERIFIERS.md).
Never edit a benchmark case to improve a number.

## License

MIT. See [LICENSE](LICENSE). Security policy: [SECURITY.md](SECURITY.md). Changes: [CHANGELOG.md](CHANGELOG.md), in detail
[docs/DEVELOPMENT_LOG.md](docs/DEVELOPMENT_LOG.md).
