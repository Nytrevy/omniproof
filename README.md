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
| Evidence Engine | append-only SHA-256-chained ledger; every record keeps the exact check, its hash, file hashes and duration; contract freezes live in the chain |
| Verifiers (6 built in + plugins) | `code`, `calc`, `research`, `document`, `skill`, `security` (+ example plugin `csv`) |
| Adversarial Auditor | 38 documented rules, mutation testing on changed lines; it can only block, never approve |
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
The installers check for Python 3.9+, never overwrite an existing installation (use `-Force` / `FORCE=1`), and print
the installed version. Or copy `skill/omniproof/` to `~/.claude/skills/omniproof/` by hand. Then start a new Claude Code
session (or run `/reload-skills`). Claude loads the skill automatically when a task needs proof, or you can type `/omniproof`.

**Command line only (optional):** `pip install .` in the repository adds an `omniproof` command, the same CLI the skill uses.

## Usage

In Claude Code, just work: "fix the bug in price.py and prove it". The skill drives the steps below. By hand, run
them in the project folder (use `omniproof` instead of `$OP` if you installed with pip):
```bash
OP="python $HOME/.claude/skills/omniproof/scripts/omniproof.py"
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
Exit codes: 0 VERIFIED, 1 PARTIALLY_VERIFIED, 2 UNVERIFIED or bad input, 3 refused by the security policy.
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
| | **OMNIPROOF 0.3** | **100%** | **0%** |
| Holdout 1 (10) | **OMNIPROOF 0.3** | **100%** | **0%** |
| Holdout 2 (12) | **OMNIPROOF 0.3** | **85.7%** | **0%** |
| Holdout 3 (16) | run the test suite | 0% | 0% |
| | OMNIPROOF 0.1 | 44.4% | 14.3% |
| | OMNIPROOF 0.2, blind | 77.8% | 14.3% |
| | **OMNIPROOF 0.3** | **88.9%** | **14.3%** |

Only the "0.2, blind" row is a blind measurement. Every 0.3 number is on cases the engine had already been tuned on,
so treat them as an upper bound. The 0.3 review fixed robustness and security bugs and changed none of these numbers.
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

```bash
python -m pip install pytest pyyaml
python -m pytest tests -q                       # 128 tests
python benchmark/run_benchmark.py               # main benchmark set
```
New verifiers: [docs/ADDING_VERIFIERS.md](docs/ADDING_VERIFIERS.md).
Rules: [CONTRIBUTING.md](CONTRIBUTING.md). Never edit a benchmark case to improve a number.

The repository verifies itself: `dogfood/contract.json` is an OMNIPROOF contract for this repo, and CI runs it.
To run it locally:
```bash
mkdir -p .omniproof && cp dogfood/contract.json dogfood/config.json .omniproof/
python skill/omniproof/scripts/omniproof.py freeze
python skill/omniproof/scripts/omniproof.py run           # expected: OMNIPROOF VERIFIED
python skill/omniproof/scripts/omniproof.py check-report
```

## License

MIT. See [LICENSE](LICENSE). Security policy: [SECURITY.md](SECURITY.md). Changes: [CHANGELOG.md](CHANGELOG.md).
