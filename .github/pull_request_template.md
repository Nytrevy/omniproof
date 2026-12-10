## What changes

## Evidence
- [ ] `python -m pytest tests -q` passes (paste the last line)
- [ ] Benchmark re-run if verdict logic changed (`python benchmark/run_benchmark.py`, then commit `benchmark/results/`). Metrics are reported as measured, including regressions.
- [ ] New verifier or check: it returns `unverifiable` when it cannot decide, never a made-up pass
- [ ] Docs updated (reference/verifiers.md, CHANGELOG.md)
