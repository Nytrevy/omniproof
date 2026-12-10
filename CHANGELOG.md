# Changelog

## 0.2.0
### Fixed (missed defects from the 0.1 benchmark)
- **Rewritten assertions** (`REG-REWRITTEN-ASSERTIONS`, blocking): if a pre-existing test loses or changes an assertion,
  verification is now blocked. Before, this was only a warning, so a regression could hide behind an edited test.
  Adding assertions is still fine. Intended behaviour changes go in the new contract field `allowed_test_edits`.
  That field is frozen with the contract, and widening it later counts as weakening the contract.
- **Untested error paths** (`AUD-UNTESTED-ERROR-PATH`, blocking): if the task or a requirement says the code must raise
  an exception (for example "n < 1 raises ValueError", or "lança KeyError"), some test file must mention that exception. Negated mentions
  ("must never raise TypeError") are ignored.
- **Research multiplier words**: `claims_file` now checks words like doubled, tripled and halved (also in Portuguese)
  against the sources, not only numbers.
- Generated files are written with LF line endings on every OS.
- Path confinement now applies the same rules on every OS: backslashes are separators, and drive-relative paths (`c:x`) are refused everywhere, as are `C:/...` paths on Linux and macOS. Found by CI on Linux and macOS.
- `tests/conftest.py` used `dict | None` annotations at runtime, which broke the test suite on Python 3.9 (found by a 3.9 grammar check).

### Added
- `code/examples` check: acceptance examples (inputs → expected output or exception) written in the contract
  before the work. They run against the agent's function no matter how good or bad the agent's own tests are.
- Holdout 3: 16 cases written before the 0.2 changes. Blind result for 0.2: 77.8% detection, up from 44.4% with 0.1 (see docs/BENCHMARK.md).
- LICENSE (MIT), SECURITY.md, issue and pull-request templates.

## 0.1.0
- First release: contract freeze, hash-chained evidence ledger, 6 verifiers, adversarial auditor with mutation probe,
  regression guardian, tamper-evident report, CLI, benchmark (main set and two holdouts).
