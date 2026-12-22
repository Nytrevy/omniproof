# Contract format (`.omniproof/contract.json`)

```json
{
  "schema": "omniproof/contract@1",
  "task": "the user's original request, verbatim",
  "category": "software | research | document | calculation | automation | security | content | skill | general",
  "requirements": [
    {"id": "R1", "text": "what must be true, measurable", "mandatory": true,
     "checks": [{"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}}]},
    {"id": "R2", "text": "friendly tone", "mandatory": false,
     "checks": [{"verifier": "none", "reason": "tone has no objective verifier"}]}
  ],
  "decisions": [{"question": "Should empty input raise or return []?", "answer": "return []"}],
  "scope": {"paths": ["src/*", "tests/*"]},
  "claims": {
    "files_modified": ["src/app.py"],
    "tests_passed": true,
    "statements": [{"text": "handles empty input", "requirement": "R1"}]
  }
}
```

A check can be written short: `{"code.pytest": {"args": ["tests"]}}` is the same as
`{"verifier": "code", "type": "pytest", "args": {"args": ["tests"]}}`, and both hash the same. Other keys of the check
(`"id"`, a note) stay as they are.

## Writing good requirements
- One requirement = one verifiable fact. Split "X and Y" into R1/R2.
- Replace vague terms with numbers: "fast" → "under 200 ms for 10k rows"; "complete" → list the sections.
- Mark optional only what the user marked optional ("se possível", "nice to have").
- Include the implicit requirements: "existing tests still pass" (handled by the baseline) and "no secrets committed"
  (`security.secrets`).

## Decisions (answers to the open questions)
`omniproof init` lists ambiguities and missing information. Ask the user (or run an interview skill first) and
record every answer in `decisions` before freezing. The answers are frozen with the criteria, so they cannot be
reinterpreted later. Without them, `omniproof review` warns `Q-OPEN-QUESTIONS`.

## Scope (against rabbit holes)
`scope.paths` lists the files the task may touch (shell-style wildcards; `*` also crosses folders). Changes outside
it are reported as `AUD-OUT-OF-SCOPE`. Anything the agent discovers along the way becomes a follow-up for the
user, not part of this task.

## Cases named in the request (`cases`)
When a requirement names cases one by one ("for example unclosed delimiters and quotes, and long tuple lists"), `init`
lists them in `cases` and `start` wants a test for each: `test_r3b_unclosed_quotes`, or `test_r3ab_...` for a test that
covers two. If `init` split the sentence wrongly, edit `cases`; what you remove is shown to the user
(`AUD-CASE-DROPPED`). For tests in other languages, `"cases_covered": {"b": "quotes.test.ts"}` records your word
(`AUD-CASE-CLAIMED`).

## Whole standards (`reference`)
"Follows CommonMark entirely" cannot be proved by examples written from memory. Put the standard's official suite in the
project before the work, read it from the tests, and set `"reference": "tests/spec.json"` on the requirement. Without
it the best result is not VERIFIED (`AUD-NO-REFERENCE`).

## Red first (`preserve`)
`omniproof red` (also run by `omniproof start`), after `freeze` and before changing any file except tests, runs
every check once. For new behaviour they
should **fail**: a check that already passes cannot show the work was done (`AUD-NOT-RED-FIRST`). Requirements
about keeping existing behaviour ("existing exports still work") pass before the work on purpose: mark them
`"preserve": true`.

## Freeze rules
- `init` saves the project as it is (`.omniproof/original.zip`, up to 100 MB, no `.env`/key files). If the code has already changed at
  `start`, the baseline and the red run use that copy plus your new tests. An existing test that lost an assertion since `init`
  stops `start`. Tests in hidden folders or in a copy of the project are never bound.
- `omniproof start` = `review` + `baseline` + `freeze` + `red` in one call. `omniproof review` (also run by `freeze`) checks the criteria themselves. A blocking finding (`Q-NO-CHECK`,
  `Q-STRUCTURAL-ONLY`, `Q-TRIVIAL-CHECK`) stops the freeze; `--accept-weak "<reason>"` overrides it only when the user
  agreed, and the reason appears in the report's limitations.
- `omniproof freeze` stores the hash and a copy of everything except `claims`, in `contract.lock.json` **and** in the
  hash-chained ledger. Deleting or hand-editing the lock file is detected (`AUD-CONTRACT-LOCK-REMOVED`,
  `AUD-CONTRACT-LOCK-MISMATCH`), and weakening is measured against the first freeze in the ledger.
- `mandatory` must be `true` or `false`; `claims.files_modified` a list of paths; `claims.tests_passed` a boolean.
- Editing requirements or checks afterwards without re-freezing → `AUD-CONTRACT-TAMPERED` (blocking).
- Re-freezing after removing or weakening requirements or checks → `AUD-CONTRACT-WEAKENED` (blocking), unless the
  reason starts with `user-approved:`. That reason is shown in the report, so only use it when the user said so.
- Adding requirements or checks is always allowed (re-freeze with a reason).

## Changing existing tests (`allowed_test_edits`)
If a pre-existing test loses or changes something it checks (an assertion, an expected value, a `parametrize` row, the whole
test), `start` refuses and `REG-REWRITTEN-ASSERTIONS` blocks the result. Rewriting the expectation is the classic way to hide a
regression. Only the user can allow it, in their own words; asking for a behaviour change is not yet that permission:
```json
"allowed_test_edits": ["tests/test_money.py::test_cents"],
"allowed_test_edits_reason": "user-approved: the old rounding test is wrong, change it"
```
Patterns use shell-style wildcards. The list is frozen with the contract, and widening it later counts as weakening.
Adding assertions to an existing test never needs permission.

## Claims (cross-examined, never trusted)
- `files_modified`: compared with the real diff from the baseline. A claimed file whose content did not change →
  `AUD-FALSE-CLAIM-FILES` (blocking). Changes that were not declared → warning.
- `tests_passed: true`: there must be an engine-observed passing test execution in the same run, or
  `AUD-FALSE-CLAIM-TESTS` (blocking).
- `statements`: each one is linked to a requirement. Statements about unproven requirements are listed as warnings.
