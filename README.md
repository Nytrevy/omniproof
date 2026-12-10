# OMNIPROOF

[![CI](https://github.com/Nytrevy/omniproof/actions/workflows/ci.yml/badge.svg)](https://github.com/Nytrevy/omniproof/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**A trust and verification layer for AI agents. No task counts as done without evidence.**

## What it is

OMNIPROOF is an Agent Skill for Claude Code, backed by a deterministic verification engine written in Python
with the standard library only. Before an agent says "done", it has to:

1. turn the request into a **contract** of checkable requirements, frozen before the work starts;
2. let **independent verifiers** observe the result themselves: run tests, recompute numbers with Decimal,
   check quotes and citations against sources, inspect documents, validate skills, scan for secrets;
3. pass an **adversarial audit** that looks for reasons the result is wrong. The audit uses mutation testing,
   checks claimed actions that never happened, vacuous tests, criteria weakened after the fact, stale or edited evidence,
   and prompt injection;
4. pass a **regression check** against a snapshot taken before the work;
5. receive a **proof report**: `VERIFIED`, `PARTIALLY_VERIFIED` or `UNVERIFIED`. The report is derived only from a
   hash-chained evidence ledger, and `check-report` detects forged or stale reports.

What the agent says is recorded as `claimed` and **never** counts as proof. The engine spends no LLM tokens.

## How it works

```
request ─► analyze/init ─► contract.json ─► baseline + freeze ─► agent works ─► omniproof run
                                                                                 ├─ verifiers (observe)
                                                                                 ├─ regression guardian
                                                                                 ├─ adversarial auditor
                                                                                 └─► ledger ─► report
```
| Module | What it does |
|---|---|
| Requirement Intelligence | requirements, mandatory/optional, vague terms, missing information, category, verification level (`skip`/`light`/`full`) |
| Execution Planner | dependency graph, parallel layers, risk, steps needing authorization, attempt limits and escalation |
| Evidence Engine | append-only SHA-256-chained ledger; evidence kinds `observed` / `inferred` / `assumed` / `claimed` |
| Verifiers (6 built in + plugins) | `code`, `calc`, `research`, `document`, `skill`, `security` (+ example plugin `csv`) |
| Adversarial Auditor | 15+ rules, mutation testing on changed lines; it can only block, never approve |
| Regression Guardian | per-test outcomes, removed or edited tests, removed public API, deleted files |
| Proof Report | JSON + Markdown, digest, anti-forgery check |

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Installation

Requires Python 3.9+. PyYAML is optional; JSON configs need nothing.

```bash
git clone https://github.com/Nytrevy/omniproof.git
cd omniproof
```

**Windows (PowerShell):**
```powershell
.\install.ps1                         # personal: ~/.claude/skills/omniproof
.\install.ps1 -Project C:\path\repo   # one project only
```
**macOS / Linux:**
```bash
./install.sh                          # personal
./install.sh /path/to/repo            # one project only
```
Or copy `skill/omniproof/` to `~/.claude/skills/omniproof/` by hand. Then start a new Claude Code session
(or run `/reload-skills`). Claude loads the skill automatically when a task needs proof, or you can type `/omniproof`.

## Usage

In Claude Code, just work: "fix the bug in price.py and prove it". The skill drives the steps below. By hand:
```bash
OP="python ~/.claude/skills/omniproof/scripts/omniproof.py"
$OP triage "Calcule a parcela do financiamento"      # skip | light | full
$OP init "Add truncate(text, n) to textutils.py…"     # writes .omniproof/contract.json draft + ambiguities
# edit .omniproof/contract.json: give every requirement real checks
$OP baseline && $OP freeze                            # BEFORE changing anything
# … do the work, fill "claims" in the contract …
$OP run                                               # exit 0 VERIFIED · 1 PARTIAL · 2 UNVERIFIED · 3 refused
$OP check-report                                      # forged? stale?
```
Example contracts for code, finance, research, documents and skills: [skill/omniproof/examples/](skill/omniproof/examples/).
Every check type: [skill/omniproof/reference/verifiers.md](skill/omniproof/reference/verifiers.md).
Configuration: [skill/omniproof/config/omniproof.yaml](skill/omniproof/config/omniproof.yaml).

## Reading the report

`VERIFIED` means every mandatory requirement has passing evidence the engine observed, and nothing blocking was found.
`PARTIALLY_VERIFIED` means some mandatory requirements are proven. `UNVERIFIED` means none are proven, or there is no evidence.
Each requirement shows VERIFIED, FAILED or UNVERIFIED with its evidence. Blocking findings explain what to fix,
and the report always lists the **limitations** of that verification.
Every finding rule is explained in [skill/omniproof/reference/report.md](skill/omniproof/reference/report.md).

## Benchmark

Sixty-six hand-labelled cases: bugs, ignored requirements, wrong numbers, false facts, fabricated citations, incomplete
files, weak or skipped tests, hidden regressions, leaked secrets, injection, fake claims and weakened criteria.

| Set | Condition | Detection | False positives |
|---|---|---|---|
| Main (28, development) | agent self-report | 0% | 0% |
| | run the test suite | 10% | 0% |
| | **OMNIPROOF 0.2** | **100%** | **0%** |
| **Blind holdout 3 (16)** | run the test suite | 0% | 0% |
| | OMNIPROOF 0.1 | 44.4% | 14.3% |
| | **OMNIPROOF 0.2** | **77.8%** | **14.3%** |

The one false positive on holdout 3 is an error in the case itself (its contract asks for 2 tests, and the output has 1).
The engine enforced the contract correctly, and the case was left unchanged.

Cost: about 1.5 s per case (median), 0 LLM tokens in the engine. The full method, every intermediate run (including an
overfitted threshold that a holdout exposed, with 80% false positives) and the threats to validity are in
[docs/BENCHMARK.md](docs/BENCHMARK.md). Reproduce with `python benchmark/run_benchmark.py`.

## Limitations

The main blind spot is a bug in a branch that weak, agent-written tests never reach, when the spec names no exception
for it. Mutation testing only warns between 50% and 80% killed. Add `code.examples` acceptance examples to close that gap. Research checks are offline (remote URLs are `unverifiable`).
Subjective quality has no verifier. The runner is a policy layer, not a sandbox, and the ledger is tamper-evident,
not tamper-proof. Full list and next steps: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Contributing

Tests: `python -m pytest tests -q`. New verifiers: [docs/ADDING_VERIFIERS.md](docs/ADDING_VERIFIERS.md).
Rules: [CONTRIBUTING.md](CONTRIBUTING.md). Never edit a benchmark case to improve a number.

The repository verifies itself: `dogfood/contract.json` is an OMNIPROOF contract for this repo, and CI runs it.

## License

MIT. See [LICENSE](LICENSE). Security policy: [SECURITY.md](SECURITY.md). Changes: [CHANGELOG.md](CHANGELOG.md).
