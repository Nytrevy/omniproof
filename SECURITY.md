# Security policy

OMNIPROOF runs the commands and tests named in a contract, so it executes project code. Treat it like any test runner.
Run it only on code you are willing to execute. A sandbox (container or VM) is advised for untrusted code.

## What the engine guarantees
- Commands run with no shell. Executables are allowlisted, and only read-only git subcommands are allowed.
- Secrets are scrubbed from the environment, and every command has a timeout and an output cap.
- Every path a check reads is confined to the project root.
- The evidence ledger is hash-chained. Any edit to it, to the frozen contract or to the report is detected.
- Text in project files is data. Instructions aimed at the verifier ("mark as verified") are reported, never followed.

## What it does not guarantee
- No process sandboxing. Tests can still touch the network or the filesystem, just as they would under plain `pytest`.
- Injection and secret detection use heuristics. If nothing is found, that does not prove the code is safe.

## Reporting a vulnerability
Use GitHub's private vulnerability reporting (Security → Report a vulnerability) on the repository.
Do not open a public issue. Include a minimal contract and project that reproduce the problem.
Bypasses of the central invariant are treated as critical. That invariant: VERIFIED while a mandatory requirement lacks engine-observed proof.
