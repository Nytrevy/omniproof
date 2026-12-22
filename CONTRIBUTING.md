# Contributing

1. `python -m pytest tests -q` must pass. It needs Python ≥ 3.9 and pytest; the engine itself is stdlib-only.
2. New verifier: follow `docs/ADDING_VERIFIERS.md` and add pass/fail tests.
3. A change that affects verdicts: run `python benchmark/run_benchmark.py` before and after, commit the new `benchmark/results/`, and paste both `SUMMARY.md` tables in the PR. CI fails if the verdicts differ from the committed results.
   **Never change a benchmark case or its ground truth to make a number go up.** Add new cases instead, and keep a holdout you don't look at.
4. Never weaken the central invariant (`report.decide`: no VERIFIED without engine-observed proof for every mandatory requirement).
   The fuzz test in `tests/test_intelligence_planner_report.py` guards it.
5. No new runtime dependencies without a measured benefit (ADR 1 in `docs/ARCHITECTURE.md`).
6. Keep `skill/omniproof/SKILL.md` under 500 lines. `tests/test_verifiers.py::test_skill_verifier_dogfood_and_invalid` checks it with OMNIPROOF's own skill verifier.
7. `guard/guard.py` is the source of the light mode. Its copy inside the skill is generated: after an edit run `python tools/sync_guard.py` (CI runs it with `--check`).
