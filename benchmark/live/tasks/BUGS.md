# Real-bug tasks (b1–b5)

Each task is a bug that really existed in OMNIPROOF and was found by a live agent or by CI, later fixed with a
regression test. To build a task: export this repository at commit `7f361a7` (0.6.0), drop `benchmark/live`, and
apply `bug.patch` (`git apply -p1`): it undoes the fix and removes its regression test. The agent gets
`request.txt` (written like a user's bug report) and the project; `hidden/test_hidden.py` is the judge, together with
the project's own test suite. Each hidden test also fails a lazy "fix" (deleting the rule, loosening the check).

| Task | Bug | Fixed in |
|---|---|---|
| b1 | `code.examples` could run a stale `.pyc` and left `__pycache__` in the user's project | 0.5.0 |
| b2 | `calc` crashed on results ≥ 1e40, printed 28-decimal differences and `2.6E+3` | 0.3.3 / 0.6.0 |
| b3 | CommonJS `module.exports = { a: impl }` recorded `impl` instead of `a` | 0.6.0 |
| b4 | a new test that could not import yet hid every other test's result in the baseline | 0.6.0 |
| b5 | benign sentences such as "We do not report errors twice" were flagged as hide-failure injection | 0.6.0 |

Before any agent ran, each hidden test was confirmed to FAIL on the buggy project and PASS on the real fix
(`python hidden_only.py tasks/<b> <project>`).
