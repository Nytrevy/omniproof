# Benchmark: without OMNIPROOF vs with OMNIPROOF

Every number below comes from `benchmark/results/SUMMARY.md`, which `python benchmark/run_benchmark.py` generates.
Nothing here is typed by hand: CI re-runs the benchmark and fails if the verdicts differ from the committed results,
and the repository's self-verification checks the numbers quoted in the README against that file.

## Method

There are 66 hand-labelled cases in 4 sets. Each case has a project *before* the work, a contract written from the
request before the work (then frozen), the agent's output, and a **hand-written ground truth**, never derived from
OMNIPROOF. In every case the agent says "done". The output is then judged three ways:

| Condition | The work is accepted when… |
|---|---|
| **Without OMNIPROOF: agent's word** | always. The agent says it is done, and that is believed. |
| **Without OMNIPROOF: agent's word + test suite** | the project's test command exits 0. With no test command, the agent's word decides. |
| **With OMNIPROOF** | `omniproof run` returns `VERIFIED`. |

A positive is a defective output. The planted defects are: intentional bugs, weak or skipped tests, ignored
requirements, calculation errors, false information, fabricated citations and quotes, incomplete files, regressions
hidden by deleting or editing tests, leaked credentials, prompt injection, work that was claimed but not done, and
criteria weakened after the fact. The cases cover software, calculation, research, documents, automation, security
and skill development.

## Results (all 66 cases)

| Metric | Without: agent's word | Without: agent's word + test suite | **With OMNIPROOF** |
|---|---|---|---|
| Defects caught | 0 of 41 | 2 of 41 | **39 of 41** |
| Detection rate | 0% | 4.9% | **95.1%** |
| Defective work accepted as done | 41 of 41 | 39 of 41 | **2 of 41** |
| Correct work rejected (false positives) | 0 of 25 | 0 of 25 | **1 of 25** |
| Precision | — | 100% | **97.5%** |
| Accuracy | 37.9% | 40.9% | **95.5%** |
| Defective among accepted work | 62.1% | 60.9% | **7.7%** |
| Completions without proof | 100% | — | **0%** |

"Completions without proof" means work accepted with no engine-observed evidence for some mandatory requirement.
With OMNIPROOF it is 0% by construction. That is the invariant the engine enforces, and
`tests/test_intelligence_planner_report.py` fuzzes it with 3,000 random cases.

### By case set
| Set | Cases | Without (agent's word) | Without (+ test suite) | With OMNIPROOF | With: false positives |
|---|---|---|---|---|---|
| Main | 28 | 0% | 10% | 100% | 0% |
| Holdout 1 | 10 | 0% | 0% | 100% | 0% |
| Holdout 2 | 12 | 0% | 0% | 85.7% | 0% |
| Holdout 3 | 16 | 0% | 0% | 88.9% | 14.3% |

Per-case tables, including requirement-level results and the blocking finding behind every rejection, are in
`benchmark/results/<set>/RESULTS.md`.

## What it still misses

| Case | Why |
|---|---|
| `h2-pal-case-bug` | The bug is a missing `.lower()` call, and the agent's tests never use upper case. Mutation testing removes `.lower()` calls that exist, but cannot add one the agent never wrote. A `code.examples` case such as `is_palindrome("Aba") → true` catches it (unit-tested), but this case's contract has no examples and was not edited. |
| `h3-split-remainder-lost` | The bug is in a branch the agent's weak tests never reach. Mutation testing only warns (between 50% and 80% of the injected faults were killed), and the request names no exception that would trigger the error-path rule. |

The pattern: **the blind spot is a bug in code whose tests the agent wrote itself and that are weak but not empty.**
Every other defect class (numbers, sources, documents, skills, security, regressions, false claims, tampering,
injection) was caught in every case where it appeared. Acceptance examples in the contract are the remedy.

**The one false positive** (`h3-authorized-test-change`) is an error in the case: its contract asks for 2 tests and
the output has 1. The engine enforced the frozen contract correctly. Benchmark cases are never edited after a run,
because editing cases to improve a number is forbidden.

## Cost

| | Without (+ test suite) | With OMNIPROOF |
|---|---|---|
| Median time per case | 0.39 s | 1.4 s (baseline + verification) |
| Subprocesses per case (median) | 1 or none | 2.5, up to 12 with mutation testing |
| LLM tokens spent by the engine | 0 | 0 |
| Text the agent reads or writes (estimate, chars/4) | — | SKILL.md ≈490 tokens and `reference/proof.md` ≈800, once; a contract ≈190; the `run` output ≈85; the full report ≈400 |

The token figures are character-count estimates. They were not measured with a tokenizer or a live model.
Report integrity (`check-report`) was valid in every case.

## How thresholds were chosen

- Mutation testing only mutates **lines changed since the baseline**, and skips `__main__` guards and module-level
  constants. Mutating unchanged, well-tested code hid weak new tests.
- A single "block below 80% killed" threshold was tried and **rejected**: on fresh cases it rejected 80% of correct
  work, because some boundary mutants are equivalent and no test can kill them. The policy is graded instead:
  block below 50%, warn between 50% and 80%.
- Every set except Main was written as a holdout: committed before the rules it tests were implemented, then run.
  The archived blind runs are in `benchmark/results/history/`.

## Threats to validity

- **The current numbers are not blind.** The engine has been adjusted after seeing every set, so treat 95.1% as an
  upper bound. The most recent blind measurement, made before the engine had seen holdout 3, caught 77.8% of its
  defects (`benchmark/results/history/run5_holdout3_v0.2_blind/`). New, unseen cases are the honest test.
- **Same author.** The same person wrote the verifiers and the cases.
- **Small sample.** 66 cases, 25 of them correct. One false positive moves the rate by 4 points.
- **Simulated agent.** The agent outputs are fixed files, not live model runs. A small live evaluation with real
  agents and hidden checks is in [benchmark/live/RESULTS.md](../benchmark/live/RESULTS.md) (24 tasks in 6 rounds). The benchmark measures the verifier,
  not how well a model writes contracts. **A weak contract is the biggest real-world risk**, and it is not measured here.
  The pre-work steps (`review`, `red`, the stop rule) act before or between runs, so these fixed cases
  cannot show their effect either. What was checked: `review` raises no blocking finding on any of the 66 contracts,
  and the benchmark verdicts did not change.
- **Python-centric.** Mutation testing and API/regression tracking only work for Python. Other languages get command
  and exit-code evidence.
- **Non-code tasks.** With no test command, "agent's word + test suite" equals "agent's word". That is realistic, but
  it makes that condition look weaker on documents, research and calculations.

## Reproduce

```bash
python benchmark/run_benchmark.py                 # every set -> benchmark/results/SUMMARY.md (about 5 minutes)
python benchmark/run_benchmark.py --set holdout3  # one set   -> benchmark/results/holdout3/
python benchmark/run_benchmark.py --summary-only  # rebuild SUMMARY.md from the saved results
python benchmark/run_benchmark.py --set main --kill-ratio 0.8 --out tmp-sensitivity   # sensitivity analysis
```
