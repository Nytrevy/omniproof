# OMNIPROOF

[![CI](https://github.com/Nytrevy/omniproof/actions/workflows/ci.yml/badge.svg)](https://github.com/Nytrevy/omniproof/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**A trust and verification layer for AI agents. No task counts as done without evidence.**

| | Without OMNIPROOF | **With OMNIPROOF** |
|---|---|---|
| Defects caught (41 planted) | 2 (4.9%) | **39 (95.1%)** |
| Correct work rejected (25 correct) | 0 | **1** |
| Work accepted with no proof | 100% | **0%** |

<sub>66 hand-labelled cases. "Without" = the agent's word plus the project's test suite. Not a blind measurement; see [Benchmark](#benchmark).</sub>

## What it is

OMNIPROOF is an Agent Skill for Claude Code, backed by a deterministic verification engine written in Python
with the standard library only. Before an agent says "done", it has to:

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
request ─► init ─► contract.json ─► review ─► baseline + freeze ─► red ─► agent works ─► omniproof run
                                                                          ├─ verifiers (observe)
                                                                          ├─ regression guardian
                                                                          ├─ adversarial auditor
                                                                          └─► ledger ─► report
```

| Module | What it does |
|---|---|
| Requirement Intelligence | requirements, mandatory/optional, vague terms, missing information, category, verification level (`skip` / `light` / `full`) |
| Execution Planner | dependency graph, parallel layers, risk, steps needing authorization, attempt limits and escalation |
| Evidence Engine | append-only SHA-256-chained ledger; each record keeps the exact check, its hash, file hashes and duration |
| Verifiers | `code`, `calc`, `research`, `document`, `skill`, `security`, plus plugins (example: `csv`) |
| Contract review | 8 rules on the criteria themselves, before the work; blocking ones stop the freeze |
| Adversarial Auditor | 41 documented rules and mutation testing on changed lines; it can block, never approve |
| Regression Guardian | per-test outcomes, removed or rewritten tests, removed public API, deleted files |
| Proof Report | JSON and Markdown, digest, anti-forgery check, red-first result and the next action |

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Installation

Requires Python 3.9+. PyYAML is optional (only for YAML configs).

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
$OP triage "Calculate the loan installment"       # skip | light | full
$OP init "Add truncate(text, n) to textutils.py"   # writes a draft .omniproof/contract.json
# edit .omniproof/contract.json: real checks, the user's answers in "decisions", "scope"
$OP review                                         # weak criteria? fix them now, not after the work
$OP baseline && $OP freeze                         # BEFORE changing anything
$OP red                                            # the checks should fail before the work
# ... do the work, fill "claims" in the contract ...
$OP run                                            # verify, audit, report, NEXT: STOP | FIX | ESCALATE
$OP check-report                                   # was the report forged or is it stale?
```

| Where | What |
|---|---|
| [skill/omniproof/examples/](skill/omniproof/examples/) | complete contracts for code, finance, research, documents and skills |
| [reference/verifiers.md](skill/omniproof/reference/verifiers.md) | every check type and its arguments |
| [reference/contract.md](skill/omniproof/reference/contract.md) | the contract format and freeze rules |
| [config/omniproof.yaml](skill/omniproof/config/omniproof.yaml) | every limit and policy you can configure |

## Reading the report

| Status | Exit code | Meaning |
|---|---|---|
| `VERIFIED` | 0 | every mandatory requirement has passing evidence the engine observed, and nothing blocking was found |
| `PARTIALLY_VERIFIED` | 1 | some mandatory requirements are proven, others are not |
| `UNVERIFIED` | 2 | none are proven, or there is no evidence (also used for invalid input) |
| refused | 3 | the security policy or the run budget stopped the verification |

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
| Median time per case | 0.40 s | **1.8 s** |
| LLM tokens spent by the engine | 0 | **0** |
| Instructions the agent reads (`SKILL.md`, estimate) | — | **≈1,180 tokens**, once per task |

"Without" means the agent's word plus the project's test suite. With the agent's word alone, detection is 0%.

- **Not blind:** the engine was adjusted after seeing these cases, so read 95.1% as an upper bound. The last blind
  run caught 77.8% of defects on cases it had never seen.
- **Still missed:** bugs in code whose tests the agent wrote itself and that are weak but not empty. Adding
  acceptance examples (`code.examples`) to the contract closes most of that gap.
- **The one false positive** is an error in a benchmark case. The engine enforced that case's contract correctly.

### With real agents

11 tasks were given to fresh Haiku agents, with and without the skill, 15 runs each, and judged by hidden checks
the agents never saw ([benchmark/live/RESULTS.md](benchmark/live/RESULTS.md)). Two of the tasks have 12 rules each.

| | Without OMNIPROOF | **With OMNIPROOF** |
|---|---|---|
| Hidden checks passed | 15 of 15 | **15 of 15** |
| Reported VERIFIED while the hidden checks failed | — | **0** |
| Correct work not verified | — | 2 of 15 (one engine bug, since fixed) |
| Median tokens per run | 55,655 | **83,518** (+50%) |
| Median time per run | 19 s | **111 s** |

The agents made no mistake on these tasks even without the skill, so these runs measure the cost and show that no
false VERIFIED was given; they do not show OMNIPROOF catching more errors. The fixed benchmark above is where the
agent is wrong.

Method, per-set results and threats to validity: [docs/BENCHMARK.md](docs/BENCHMARK.md).
Generated numbers: [benchmark/results/SUMMARY.md](benchmark/results/SUMMARY.md). Reproduce with `python benchmark/run_benchmark.py`.

## Limitations

- **A weak contract is the biggest risk.** OMNIPROOF proves what the contract asks for, nothing more.
- **It costs the agent work.** With real agents: about +50% tokens and 6× the time per task (+76% on 12-rule
  tasks), mostly writing the contract. Use it where being wrong is expensive.
- **Weak tests the agent wrote** can still hide a bug in a branch they never reach. Mutation testing only warns
  between 50% and 80% killed; acceptance examples close that gap.
- **Python-centric mutation testing.** Mutation testing and public-API tracking only work for Python. Per-test
  regression tracking works with any runner that writes JUnit XML (pytest, jest, go, cargo, Maven…).
- **Offline research checks.** Remote URLs are reported as `unverifiable`.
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

MIT. See [LICENSE](LICENSE). Security policy: [SECURITY.md](SECURITY.md). Changes: [CHANGELOG.md](CHANGELOG.md).
