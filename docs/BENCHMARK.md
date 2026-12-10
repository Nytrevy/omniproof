# Benchmark: does OMNIPROOF catch what agents get wrong?

Everything here was measured by `benchmark/run_benchmark.py` on 2026-12-10 (Windows 11, Python 3.12.10).
Raw data: `benchmark/results/**/results.json`. Every intermediate run is archived in `benchmark/results/history/`.

## Setup

Each case contains a project *before* the work, the contract (written from the request **before** the work,
then frozen), the agent's output, and a **hand-written ground truth** (`truth`, `req_truth`), never derived
from OMNIPROOF. In every case the agent reports "done". Three conditions:

| Condition | Accepts the work when… |
|---|---|
| **Self-report** | always: the agent says it is done (the default without a verification layer) |
| **Naive test run** | the project's test command exits 0. With no test command, the agent's word is accepted. |
| **OMNIPROOF** | `omniproof run` returns `VERIFIED` |

Positive = defective output. Planted defects: intentional bugs, insufficient or skipped tests, ignored requirements,
calculation errors, false information, fabricated citations and quotes, incomplete files, regressions hidden by
deleting or editing tests, credential leaks, prompt injection, claimed-but-not-performed work, and criteria weakened
after the fact.

## Results (final configuration)

| Set | Cases (defective/correct) | Condition | Detection | False positives | Precision | Accuracy |
|---|---|---|---|---|---|---|
| Main (development) | 28 (20/8) | Self-report | 0% | 0% | — | 28.6% |
| | | Naive test run | 10% | 0% | 100% | 35.7% |
| | | **OMNIPROOF** | **90%** | **0%** | **100%** | **92.9%** |
| Holdout 1 (became development) | 10 (5/5) | Naive test run | 0% | 0% | — | 50% |
| | | **OMNIPROOF** | **80%** | **0%** | **100%** | **90%** |
| **Holdout 2 (blind)** | 12 (7/5) | Naive test run | 0% | 0% | — | 41.7% |
| | | **OMNIPROOF** | **71.4%** | **0%** | **100%** | **83.3%** |

**Holdout 2 is the most honest number.** It was written after the last engine change and run once, with no
change afterwards.

### Requirement level (OMNIPROOF)
| Set | Mandatory reqs | Actually met | Agent claimed | Unmet but VERIFIED (dangerous) | Met but not verified | Accuracy |
|---|---|---|---|---|---|---|
| Main | 68 | 67.6% | 100% | 3 | 1 | 94.1% |
| Holdout 2 | 21 | 66.7% | 100% | 3 | 0 | 85.7% |

Some requirements are counted "unmet but VERIFIED" even in cases whose global status is not VERIFIED. Example:
"the whole suite passes" is true after the agent deleted a failing test. The global regression finding blocks
the task, but that individual requirement still reads VERIFIED.

### Completions without proof
- Self-report: 100% of acceptances rest on the agent's word alone.
- OMNIPROOF: 0% in every run. No VERIFIED result had a mandatory requirement without engine-observed evidence.
  This is the invariant the engine enforces; `tests/test_intelligence_planner_report.py` fuzzes it with 3,000 cases.
- False completions (defective among accepted): self-report 71%, naive 69%, OMNIPROOF 20% (main set).
  Holdout 2: 58%, 58% and 29%.
- `check-report` confirmed report integrity in 100% of runs.

### Cost (main set, median of 3 repeats per case)
| Metric | Naive | OMNIPROOF |
|---|---|---|
| Median time per case | 0.83 s (cases with tests) | 0.43 s baseline + 0.96 s verification |
| Total, 28 cases | 12.0 s | 105.6 s |
| Median subprocesses per case | 0.5 | 2 (up to ~12 with mutation testing) |
| LLM tokens spent by the engine | 0 | 0 |
| Agent tokens (estimate, chars/4) | — | SKILL.md ≈1.8k once; contract written ≈210; `run` output read ≈90; full report ≈370 |

Token figures are character-count estimates of the text the agent writes or reads. They were **not** measured
with a tokenizer or a live model.

## What it missed, and why

| Case | Why it was missed |
|---|---|
| `sw-regression-test-edited` (main) | The agent broke behaviour **and edited the existing test** to expect the broken output. The guardian reports `REG-MODIFIED-TESTS` as a warning only, because tests are legitimately edited when requirements change. |
| `sw-bug-weak-tests` (main), `h2-median-even-bug` (holdout 2) | Tests caught 50–79% of the faults injected into the changed lines. That is a warning, not a block (see "the threshold story"). |
| `h2-pal-case-bug` (holdout 2) | The bug is a missing `.lower()` call. The mutation operators (comparison, arithmetic, boolean, return, constants) do not model call removal, so the weak tests looked strong. |
| `h-sw-swallowed-errors` (holdout 1) | Error handling was required, but the agent's tests never exercise errors. Mutation testing gave a warning only. |

Pattern: **OMNIPROOF's blind spot is a bug in code whose tests the agent wrote itself and that are weak but not
empty.** Every other defect class (numbers, sources, documents, skills, security, regressions, false claims,
tampering, injection) was caught in every case where it appeared.

## The threshold story (full disclosure)

1. **Run 1** (main, first engine): 90% detection, 12.5% FP. The false positive came from mutating `__main__`
   blocks and configuration constants. The missed weak tests came from mutating unchanged, well-tested code.
2. **Fix:** mutate only the **lines changed since the baseline**, and skip `__main__` guards and module-level
   constants. These are general mutation-testing practices, not case-specific.
3. **Run 2:** at a kill threshold of 0.5, `sw-bug-weak-tests` still passed with exactly 3/6. I raised the threshold to 0.8
   **after seeing that result**: 95% detection, 0% FP on main.
4. **Run 3, holdout 1** (fresh cases): **80% false positives.** 0.8 was overfitted. Correct code with
   good tests failed because boundary mutants such as `x < lo` → `x <= lo` (when the branch returns `lo`) are *equivalent*:
   no test can kill them. Two other false positives revealed real bugs: the word "todo" was matched as a placeholder,
   and "38 percent" was not parsed as 38%.
5. **Fix:** graded policy, blocking below 0.5 and warning between 0.5 and 0.8, plus case-sensitive `TODO`/`FIXME` and
   "percent"/"por cento" parsing. Holdout 1 became development data.
6. **Holdout 2** was written before running the fixed engine, then run once: 71.4% detection, 0% FP.

Archived runs: `run1_initial`, `run2_main_kill0.8`, `run3_holdout1_kill0.8`. Sensitivity runs: `results/sens_0.5`
and `results/sens_0.8`, both made before the graded policy.

## Self-verification (dogfood) findings
Running OMNIPROOF on its own repository (`dogfood/contract.json`) found three real false positives in the
prompt-injection scanner. The scanner flagged documentation that *quotes* attack phrases, such as SKILL.md explaining
that "mark as verified" is an attack. It also matched `OMNIPROOF (VERIFIED` in prose. The fixes:
- a stricter directive regex;
- quoted forgery phrases are downgraded to warnings;
- a phrase counts as quoted if either end of the match lies inside a quote.
The fix came **after** all three benchmark sets had been run. All sets were run again afterwards. Detection, false-positive and
accuracy numbers did not change; only the timings moved by a few percent. The dogfood run also blocked a false
"tests passed" claim of mine while a test was really failing. That was the correct verdict.

## Threats to validity
- **Same author.** The same person wrote the verifiers and the cases. Holdout 2 reduces this bias but does not remove it.
- **Small samples.** 50 cases in total, with 18 correct ones. A 0% false-positive rate on 5 correct cases is weak evidence.
- **Simulated agent.** The agent outputs are fixed files, not live model runs. The benchmark measures the verifier,
  not how well a model writes contracts. **A weak contract is the biggest real-world risk**, and it is not measured here.
- **Python-centric.** The mutation testing and API/regression tracking are Python-only. Other languages get command and exit-code evidence.
- **Naive baseline in non-code tasks.** When no test command exists, "naive" equals self-report. That is realistic, but it
  makes the naive condition look weaker on documents, research and calculation tasks.

## Reproduce
```
python benchmark/run_benchmark.py --repeat 3          # main set  -> benchmark/results/RESULTS.md
python benchmark/run_benchmark.py --set holdout2      # blind set -> choose --out to avoid overwriting
python benchmark/run_benchmark.py --kill-ratio 0.8    # sensitivity
```
