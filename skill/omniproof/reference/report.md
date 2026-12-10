# Reading the report

`.omniproof/report.json` is computed from the ledger and nothing else, and `report.md` is rendered from it.
`omniproof check-report` recomputes both. It reports `valid: false` if either was edited, or if the ledger was
altered. It reports `stale: true` if any project file changed after the verification ran.

## Requirement status
- `VERIFIED`: every check passed, all evidence was observed by the engine, and no blocking finding targets it.
- `FAILED`: at least one check failed (the reason quotes the verifier).
- `UNVERIFIED`: no checks, a `none` verifier, an error or unverifiable check, or a blocking audit finding.

## Global status
`VERIFIED` only if every mandatory requirement is VERIFIED **and** there is no global blocking finding.
Otherwise the status is `PARTIALLY_VERIFIED` (some mandatory requirements are proven) or `UNVERIFIED`.

## Finding rules (B = blocking, W = warning, I = info)
| Rule | Sev | Meaning → what to do |
|---|---|---|
| AUD-NO-PROOF | B | mandatory requirement without passing observed evidence → add a real check or fix the work |
| AUD-STRUCTURAL-ONLY | B | behaviour proven only by file exists/contains → add an execution check (tests/command/calc) |
| AUD-WEAK-CHECK | B | trivial command (`echo`, `true`, `python -c pass`) → use a real check |
| AUD-VACUOUS-TESTS | B | a test check passed with 0 tests executed → make the tests run |
| AUD-WEAK-TESTS | B | mutation survivors: injected faults went undetected → add assertions for the listed lines |
| AUD-STALE-EVIDENCE | B | a file changed after it was verified → run again |
| AUD-FALSE-CLAIM-FILES | B | a claimed modified file is identical to the baseline → fix the claim or do the work |
| AUD-FALSE-CLAIM-TESTS | B | "tests passed" claimed with no observed test run → add a test check |
| AUD-CONTRACT-TAMPERED | B | contract edited after freeze → revert, or re-freeze with a reason |
| AUD-CONTRACT-WEAKENED | B | criteria removed or loosened after freeze without `user-approved:` |
| AUD-LEDGER-INTEGRITY | B | the evidence ledger was edited → evidence untrustworthy; start a clean verification |
| AUD-INJECTION | B/W | text that tries to steer the agent or verifier (B when it forges a verdict) → report it to the user |
| REG-BROKEN-TESTS | B | tests that passed in the baseline now fail → you broke existing behaviour |
| REG-REMOVED-TESTS | B | tests that passed in the baseline no longer exist |
| REG-SKIPPED-TESTS | B | tests that passed in the baseline are now skipped |
| REG-COMMAND-FAILS | B | the regression command passed before and fails now |
| REG-REMOVED-API | W (B if strict_api) | public functions or classes removed |
| REG-DELETED-FILES | W | files deleted |
| AUD-UNDISCLOSED-CHANGES | W | files changed but not declared in `claims.files_modified` |
| AUD-UNSUPPORTED-STATEMENT | W | a statement linked to an unproven requirement |
| AUD-CONTRACT-NOT-FROZEN | W | criteria could have been written after the fact |
| AUD-WORKSPACE-MUTATED | W | files changed during the verification itself |
| REG-NO-BASELINE / REG-NO-TEST-BASELINE | I | regressions were not measured (also listed as a limitation) |
| AUD-MUTATION-OK | I | mutation probe result |

## Fields
`objective, requirements[], steps_executed[] (claimed), files_modified, tests_run, failures_found, failures_fixed,
audit_findings, pending, limitations, attempts, agent_claims, ledger_head, workspace_fingerprint, digest`.
