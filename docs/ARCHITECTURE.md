# OMNIPROOF — Architecture

> Principle: **a task is not done until evidence that the engine itself observed shows it is done.**
> What an agent *says* is recorded, but never counts as proof.

This page describes **proof mode**, the engine behind the skill's second mode. The skill itself (`SKILL.md`) is a page of instructions: agree on names and
examples before the work, turn them into tests. It runs no code.

## 1. Where OMNIPROOF sits

```
 user request ──► Claude (agent) ──────────────► work (code, docs, numbers…)
                    │  1. analyze/triage                │
                    │  2. writes contract.json          │
                    │  3. baseline + freeze             │
                    │  4. does the work                 ▼
                    └─ 5. `omniproof run` ──► deterministic engine (Python, stdlib)
                                                │ verifiers  → observe the work themselves
                                                │ regression → compare against the baseline
                                                │ auditor    → hunt for reasons it is wrong
                                                ▼
                                   ledger.jsonl (hash chain) ──► report.json / report.md
```

The LLM decides **what** has to be proven (the contract). The engine decides **whether** it was proven.
The engine spends 0 LLM tokens; the agent only reads a short report.

## 2. Modules (`skill/omniproof/lib/omniproof/`)

| Module | File | Responsibility |
|---|---|---|
| A. Requirement Intelligence | `requirements.py`, `classifier.py` | Splits the request into requirements (mandatory/optional), detects ambiguity, unmeasurable criteria and missing information, classifies the category and picks the verification level (`skip`/`light`/`full`). Deterministic heuristics (PT/EN). |
| B. Execution Planner | `planner.py` | Validates `plan.json`: dependencies, cycles, parallel layers, risk, destructive steps that need authorization, coverage of mandatory requirements, attempts per step with a cap (replanning). |
| C. Evidence Engine | `evidence.py` | Append-only ledger with a SHA-256 chain. Kinds: `observed` (only verifiers produce it), `inferred`, `assumed`, `claimed`. Only `observed` proves anything. |
| D. Independent Verification | `verifiers/*.py`, `engine.py` | Plugins that inspect the result themselves (run tests, recompute numbers, read files). They never read the agent's verdict. |
| E. Adversarial Auditor | `auditor.py`, `mutation.py` | Recomputes from the raw ledger, without trusting verdicts: weak checks, vacuous tests, mutation testing, stale evidence, false claims, tampered contract, prompt injection, broken ledger. It only produces findings, never approvals. |
| F. Regression Guardian | `regression.py`, `junit.py` | Baseline snapshot (hashes, Python public API, result of each test from any JUnit-writing runner) × current state: broken tests, removed tests, rewritten assertions, removed API, deleted files. |
| G. Final Proof Report | `report.py` | Pure function of (contract + ledger). Status VERIFIED / PARTIALLY_VERIFIED / UNVERIFIED, the next action (`STOP` / `FIX` / `ESCALATE`), the red-first result per requirement, digest, and `check-report` to detect a forged or stale report. |
| H. Contract Review | `quality.py` | Looks only at the contract and the request, before the work: no check, structural-only proof, checks that cannot fail, vague words, unused examples, open questions. Blocking findings stop `freeze`. `omniproof red` (in `engine.py`) runs the frozen checks before the work and records the results as `red` ledger records, which never count as proof. |
| Test binding | `binding.py` | Reads test names: `test_r3_…` (or a `TestR3…` class) proves R3. `start` adds a `code.pytest` check with exactly those tests to each requirement that has none, or only checks `init` drafted. |
| JS/TS support | `jsmut.py` | Masks strings, comments and templates, then mutates the remaining text; lists ES and CommonJS exports for the API snapshot. |
| Go / Rust support | `clike.py` | Masking (strings, runes/chars, comments), mutation sites and exported names for Go and Rust; `go test ./...` / `cargo test` when there is a go.mod / Cargo.toml. |
| Opinions | `plugins/judge.py`, `Verifier.evidence_kind` | A verifier declares `evidence_kind = "inferred"`; its records are stored as inferred and never count as proof. |
| Link check | `netcheck.py` | Opt-in existence check of remote links (`network.link_check`): no automatic redirects, every hop re-checked, private/loopback/reserved addresses refused. |
| Security | `security.py` | Safe command runner (no shell, executable allowlist, denylist, timeout, output cap, secret-free env), path confinement, secret redaction, injection detection. |
| Config | `config.py` | Defaults in code + YAML/JSON override (PyYAML optional). |

## 3. Data contracts (JSON)

### `contract.json` (written by the agent BEFORE the work, then frozen)
```json
{
  "schema": "omniproof/contract@1",
  "task": "original request",
  "category": "software",
  "requirements": [
    {"id": "R1", "text": "slugify() removes accents", "mandatory": true,
     "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}}]}
  ],
  "claims": {"files_modified": ["src/slug.py"], "tests_passed": true,
             "statements": [{"text": "accents removed", "requirement": "R1"}]}
}
```
* Every mandatory requirement needs ≥1 check from an existing verifier, or it can never be VERIFIED.
* `"verifier": "none"` + `"reason"` declares honestly that no automatic verifier exists → the requirement stays UNVERIFIED and shows up under limitations.

### Ledger record (`.omniproof/ledger.jsonl`)
`{seq, ts, run, type: freeze|run_start|check|regression|audit|run_end|note, kind, source, requirement, check_id, check{verifier,type,args}, check_hash, status, summary, data, files{path:sha256}, prev, hash}`
`freeze` records keep every frozen contract inside the chain; `run_start` also stores the lock hash and the environment
(OMNIPROOF version, Python, platform).
`hash = sha256(canonical(record without hash))`, `prev` = hash of the previous record.

### Verifier interface (plugins)
```python
class Verifier:
    name = "code"; categories = ("software",)
    def check_<type>(self, args: dict, ctx: VerifyContext) -> CheckResult: ...
# CheckResult(status="pass|fail|error|unverifiable", summary, data, files)
# Verifier.run(...) applies one error contract to every verifier and plugin:
#   ArgError -> error, PolicyError -> error (data.policy), InputTooLarge -> unverifiable, crash -> error
```
External plugins: a `.py` file listed in `plugins:` in the config, exporting `VERIFIERS = [...]`.

## 4. Status rules (a single function: `report.decide`)
1. Requirement: no checks → UNVERIFIED; any `fail` → FAILED; any `error`/`unverifiable` → UNVERIFIED; all `pass` → VERIFIED; a blocking audit finding on it → downgraded.
2. Global: **VERIFIED only if** every mandatory requirement is VERIFIED **and** there are no blocking findings (audit, regression, integrity). Otherwise PARTIALLY_VERIFIED if some mandatory requirement is VERIFIED, else UNVERIFIED.
3. Invariant tested in `tests/test_report.py`: there is no input that produces VERIFIED with an unproven mandatory requirement.

## 5. Architectural decisions (ADR)
| # | Decision | Reason | Cost |
|---|---|---|---|
| 1 | Python stdlib only (PyYAML optional) | install = copy a folder; no supply chain | hand-written YAML/junit/AST parsers |
| 2 | Deterministic engine, LLM only writes the contract | cheap, reproducible, can't be persuaded | semantic checks ("is the text good?") are out → declared as a limitation |
| 3 | Contract frozen before the work | prevents loosening the criteria after failing | the agent can still write a weak contract → auditor flags weak checks |
| 4 | Hash-chained ledger + report derived from it | detects edits to evidence/report | tamper-evident, not tamper-proof (an agent with disk access can rebuild everything; see LIMITATIONS) |
| 5 | Mutation testing in the auditor | measures whether the tests catch errors, not just whether they pass | costs N extra test runs (cap configurable) |
| 6 | Runner without a shell + allowlist | reduces accidental damage and injection | it is not a sandbox: tests run the project's own code |
| 7 | Run budget (`max_verify_runs`) | avoids infinite fix loops | the user raises it in the config |

## 6. Main risks
* Badly written contract (the LLM picks weak checks) → mitigated by the auditor's `AUD-WEAK-CHECK`/`AUD-STRUCTURAL-ONLY` rules and by mutation testing.
* Categories with no objective verifier (creative content) → declared as UNVERIFIED, never "approved".
* Large projects: hashing and mutation cost time → `workspace.ignore`, mutant cap.
