# Archived benchmark runs

Earlier runs, kept unchanged so the development of the engine stays auditable. The current results are one folder up
(`../SUMMARY.md` and one folder per case set). Nothing here is used by the README.

| Run | What it shows |
|---|---|
| `run1_initial` | first engine on the main set |
| `run2_main_kill0.8` | a single 80% mutation threshold, chosen after seeing the main set |
| `run3_holdout1_kill0.8` | that threshold on fresh cases: 80% of correct work rejected, so it was dropped |
| `run4_holdout3_v0.1_engine` | the 0.1 engine on holdout 3, before the 0.2 rules existed |
| `run5_holdout3_v0.2_blind` | the last blind run: the 0.2 engine on holdout 3, which it had never seen (77.8% detection) |
| `sensitivity_kill0.5_old_policy`, `sensitivity_kill0.8_old_policy` | threshold sensitivity, before the graded policy |
