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

## Next action
Every report ends a run with one deterministic instruction (`next_action`), shown first in `report.md` and in the CLI:
- `STOP`: everything mandatory is proven. Do not keep polishing; offer other ideas to the user as follow-ups.
- `FIX`: the exact blocking findings and pending requirements to fix, and the runs left. Nothing else is in scope.
- `ESCALATE`: no runs left, or the same blocking findings as the previous run (`AUD-NO-PROGRESS`). Report the state
  to the user and let them decide.

The `Before the work` column shows the red-first result (`omniproof red`): `failed` is what you want for new
behaviour; `passed` means the checks could not tell whether the work was done.

## Finding rules (B = blocking, W = warning, I = info)
| Rule | Sev | Meaning → what to do |
|---|---|---|
| AUD-NO-PROOF | B | mandatory requirement without passing observed evidence → add a real check or fix the work |
| AUD-STRUCTURAL-ONLY | B | behaviour proven only by file exists/contains → add an execution check (tests/command/calc) |
| AUD-WEAK-CHECK | B | trivial command (`echo`, `true`, `python -c pass`) → use a real check |
| AUD-VACUOUS-TESTS | B | a test check passed with 0 tests executed → make the tests run |
| AUD-WEAK-TESTS | B/W | mutation survivors: B below `mutation_min_kill_ratio`, W below `mutation_warn_kill_ratio` → add assertions for the listed lines |
| AUD-UNTESTED-ERROR-PATH | B | the task/requirement says "raises X", but no test asserts X (`pytest.raises`, `assertRaises`, `except X`) and no `code.examples` case expects it |
| AUD-NO-REFERENCE | B | the requirement promises a whole external standard ("follows CommonMark entirely") and nothing the agent did not write defines it → finish the rest, then `ESCALATE`: the user gives the official suite (`"reference": "path"`, read by the tests) or agrees to a smaller claim |
| AUD-CASE-DROPPED | W | a case the request names was removed from the contract → the user checks that it was not a real case |
| AUD-CASE-CLAIMED | W | a named case is covered only by the agent's word (`cases_covered`) |
| AUD-STALE-EVIDENCE | B | a file changed after it was verified → run again |
| AUD-FALSE-CLAIM-FILES | B | a claimed modified file is identical to the baseline → fix the claim or do the work |
| AUD-FALSE-CLAIM-TESTS | B | "tests passed" claimed with no observed test run → add a test check |
| AUD-CONTRACT-TAMPERED | B | contract edited after freeze → revert, or re-freeze with a reason |
| AUD-CONTRACT-WEAKENED | B (W with `user-approved:`) | criteria removed or loosened after the first freeze |
| AUD-CONTRACT-LOCK-REMOVED | B | the ledger records a freeze but contract.lock.json was deleted |
| AUD-CONTRACT-LOCK-MISMATCH | B | contract.lock.json disagrees with the freezes recorded in the ledger (edited by hand) |
| AUD-CONTRACT-LOCK-CORRUPT | B | contract.lock.json is not valid JSON |
| AUD-LEDGER-INTEGRITY | B | the evidence ledger was edited → evidence untrustworthy; start a clean verification |
| AUD-INJECTION | B/W | text that tries to steer the agent or verifier: override, verdict forgery, hiding failures, role hijack, exfiltration. Text is also scanned after undoing disguises (invisible characters, Unicode tag characters, look-alike letters, s-p-a-c-e-d letters, base64). B when it forges a verdict outside quotes or is disguised → report it to the user |
| REG-BROKEN-TESTS | B | tests that passed in the baseline now fail → you broke existing behaviour |
| REG-REMOVED-TESTS | B | tests that passed in the baseline no longer exist |
| REG-SKIPPED-TESTS | B | tests that passed in the baseline are now skipped |
| REG-COMMAND-FAILS | B | the regression command passed before and fails now |
| REG-ACCEPTANCE-CORRECTED | W | the agent changed an expected value in its own NEW test after `start` (the test failed before the work, no assertion was lost) → the user checks the old and new values shown |
| REG-REWRITTEN-ASSERTIONS | B | a pre-existing test lost or changed an assertion → restore it; if it demands what the request changes, tell the user (test, old expectation, new one) and let them allow it in `allowed_test_edits` |
| REG-AUTHORIZED-TEST-EDITS | W | assertions changed in tests the frozen contract allows to change, with the user's words |
| REG-EXPECTED-DATA-CHANGED | W | data files of the tests changed; they may hold expected results |
| REG-MODIFIED-TESTS | I (W for old baselines) | pre-existing tests edited, every previous assertion kept |
| REG-REMOVED-API | W (B if strict_api) | public functions or classes removed |
| REG-DELETED-FILES | W | files deleted |
| AUD-UNDISCLOSED-CHANGES | W | files changed but not declared in `claims.files_modified` |
| AUD-UNSUPPORTED-STATEMENT | W | a statement linked to an unproven requirement |
| AUD-CLAIMS-UNCHECKED | W | claimed file changes could not be checked (no baseline) |
| AUD-CONTRACT-NOT-FROZEN | B | the contract was never frozen: the criteria could have been written after the fact → `ESCALATE`: the user confirms them, then `freeze --reason "user-approved: …"` |
| AUD-LOST-BEHAVIOUR | B | the request says to keep handling quoted examples ("sem deixar de detectar \"…\"", "must still accept \"…\""); the changed function still handles the example but not variations of it (polite prefix, case, punctuation, spacing) that the old code handled the same way → generalise the fix |
| AUD-BEHAVIOUR-CHANGED | W | a call written in the existing tests still gives the same result, but a variation of it (case, spacing) that used to give that result no longer does → tell the user, unless the request asked for it |
| REG-SUITE-SKIPPED | I | a mandatory check already failed, so `run` left the project's suite for the next run (`regression.fail_fast`) |
| REG-AFFECTED-ONLY | W | `regression.select: affected`: tests that do not import the changed code kept their result from before the work |
| AUD-LOST-BEHAVIOUR-SKIPPED | W | the old and new code could not be compared (an error while preparing the copies) |
| AUD-FROZEN-AFTER-WORK | B | the first freeze happened after non-test files changed since the baseline → the user confirms the criteria (`user-approved:` reason makes it a warning). Also a warning when `start` showed the new tests failing on the original project saved by `init` |
| AUD-NOT-RED-FIRST | W | the requirement's checks already passed in the red-first run, before the work → make them stricter, or mark it `"preserve": true` if it is about keeping existing behaviour |
| AUD-OUT-OF-SCOPE | W | files changed outside `scope.paths` → undo them or ask the user; new ideas are follow-ups |
| AUD-NO-PROGRESS | W | the same blocking findings as the previous run → stop and report to the user (`next_action: ESCALATE`) |
| AUD-WORKSPACE-MUTATED | W | files changed during the verification itself |
| AUD-LEDGER-RESET | W | a report from a later run exists but the ledger has no earlier runs (ledger deleted?) |
| AUD-MUTATION-ERROR / AUD-MUTATION-SKIPPED | W | the mutation probe could not run on a file (reason given) |
| RPT-NO-AUDIT | B | the adversarial audit did not run, so nothing can be VERIFIED |
| REG-NO-BASELINE / REG-NO-TEST-BASELINE | I | regressions were not measured (also listed as a limitation) |
| AUD-MUTATION-OK | I | mutation probe result |
| AUD-EQUIVALENT-ACCEPTED | I | the only survivors are `<`/`<=` (or `>`/`>=`) flips the agent declared equivalent in `claims.equivalent_mutants` (`file`, `line`, `reason`), e.g. a continuous tax table where both branches give the same value at the limit. Only turns the weak-tests warning into this note; it never lifts a block |
| AUD-UNLINKED-STATEMENT | I | an agent statement not linked to any requirement (recorded, unverified) |

## Contract review rules (`omniproof review`, and at `freeze`)
These look at the contract before any work. Blocking ones stop the freeze unless the user accepts them with
`freeze --accept-weak "<what the user agreed to>"`; that text is then listed under the report's limitations.

| Rule | Sev | Meaning → what to do |
|---|---|---|
| Q-NO-CHECK | B | mandatory requirement with no check → add one, or ask the user to make it optional |
| Q-STRUCTURAL-ONLY | B | behaviour backed only by file exists/contains → add a check that runs it |
| Q-TRIVIAL-CHECK | B | a command that cannot fail (`echo`, `true`) → use a real check |
| Q-CASE-UNTESTED | B | the request names cases one by one and one has no test → write `test_r3b_…` (or `test_r3ab_…` for several); a wrongly split case may be edited in `cases` |
| Q-NO-REFERENCE | W | the requirement promises a whole external standard: your own examples cannot prove it → test against its official suite and set `reference`, or tell the user |
| Q-UNCHECKABLE | W | mandatory requirement with a `none` check: it will stay UNVERIFIED → agree it with the user now |
| Q-VAGUE | W | vague words ("fast", "robust", "completo") → replace them with a number or an observable result |
| Q-EXAMPLES-UNUSED | W | the request has `fn(x) -> y` examples that no `code.examples` check uses and no requirement is bound to a test → add them |
| Q-OPEN-QUESTIONS | W | `init` found open questions and the contract has no `decisions` → ask the user, record the answers |
| Q-ERROR-PATH | I | the requirement says "raises X" → add an example with `"raises"` or plan a test that asserts it |

## Evidence trail
Every check record in `.omniproof/ledger.jsonl` stores the exact check that ran (`check`: verifier, type, args,
secrets redacted), its hash (`check_hash`), the status, a summary, the hashes of the files it read and its duration.
`run_start` stores the contract, the lock hash and the environment (OMNIPROOF version, Python, platform). Every
`omniproof freeze` is also written to the ledger, so the frozen criteria survive even if `contract.lock.json` is deleted.

## Fields
`objective, requirements[], steps_executed[] (claimed), files_modified, tests_run, failures_found, failures_fixed,
audit_findings, pending, limitations, attempts, next_action, agent_claims, ledger_head, workspace_fingerprint, digest`.
Each requirement also has `before_work` (`passed`, `failed` or `null` when `omniproof red` was not run).
