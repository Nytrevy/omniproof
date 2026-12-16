# Known limitations

These are stated honestly so nobody reads VERIFIED as more than it is.

## What VERIFIED does and does not mean
VERIFIED means that **every mandatory requirement *in the contract* has passing evidence the engine observed itself,
and the auditor found nothing blocking.** It does not mean the work is correct in every respect the contract leaves out.
A weak contract yields a weak VERIFIED. The auditor flags obviously weak checks (structural-only, trivial commands,
vacuous or weak tests), but it cannot invent requirements the user never stated.

## Verification gaps
| Area | Limitation |
|---|---|
| Weak but non-empty tests | Mutation testing blocks only below 50% killed. Between 50% and 80% it warns. A bug in a branch the tests never reach is caught only when the spec names an exception for it (`AUD-UNTESTED-ERROR-PATH`) or the contract has `code.examples`. Both bugs the benchmark still misses come from here. |
| Error-path rule | Needs the exception **name** in the request or a requirement ("raises ValueError"). A test must assert it (`pytest.raises`, `assertRaises`, `except ValueError`) or a `code.examples` case must expect it; a bare mention does not count. Specs that describe errors without naming them ("fails on bad input") are not covered. |
| Mutation operators | Inside functions: comparison, arithmetic, boolean, `not`, `return`, integer/boolean constants, removal of argument-less normaliser calls (`.lower()`, `.upper()`, `.strip()`, `.lstrip()`, `.rstrip()`, `.casefold()`, `.title()`, `.capitalize()`), integer slice bounds ±1, and non-empty string constants (messages, docstrings, f-strings, format strings and dict keys are skipped). Mutation measures the tests on the code that **exists**: a call the agent forgot to write (the `h2-pal-case-bug` pattern) produces no mutant, so only `code.examples` catches it. Calls with arguments and other method calls are not removed. Python only. |
| Edited existing tests | Blocked when a pre-existing test loses or changes an assertion (`REG-REWRITTEN-ASSERTIONS`), unless the frozen contract lists it in `allowed_test_edits`. Edits that keep every assertion but change the setup (e.g. the input data) are only `info`. Python test files only. |
| Research | Offline by design. Remote URLs are never fetched, so they are `unverifiable`. Only local copies ground claims. Paraphrases are checked through numbers, quotes and keywords, not meaning. Ambiguous separators such as "1,150" are parsed the same way on both sides. Consistent, but "1,150" vs "1.15" cannot be told apart. |
| Content / creativity | Tone, persuasiveness and style have no objective verifier. Declare them `none`; they stay UNVERIFIED. |
| Automation side effects | Only local outputs and exit codes are observed. Effects on external systems (emails sent, APIs called) are not. |
| Security | Static patterns (secrets, dangerous calls, unpinned dependencies, injection phrases). Finding nothing is not proof of security. |
| Prompt-injection detection | Regex heuristics in English and Portuguese. Paraphrased or encoded injections can pass. Precision is tested on a small corpus. Forgery phrases inside quotes become warnings, so an attacker who wraps a directive in quotes gets a warning, not a block. |
| Requirement Intelligence | Keyword heuristics. They surface vague terms and missing information, but do not *understand* the request. The agent writes the real contract. Acceptance examples are drafted as `code.examples` only when written as a call with literal arguments (`fn("Aba") -> True`, `fn(10) == 20`, `fn("") raises ValueError`); examples described in prose ("an empty string should fail") are not extracted, and the file is only filled in when the request names exactly one `.py` file or the clause names it. |
| Contract review | It catches the *shape* of weak criteria (no check, structural-only, a command that cannot fail, vague words, examples in the request left unused, open questions with no recorded answer). It cannot tell whether a well-formed check tests the right thing, or whether the user's answers in `decisions` are what the user really meant. A fully forgotten requirement is invisible to it. |
| Cost with real agents | In live runs on two 12-rule tasks (6 runs per side, Haiku, latest version) the skill added about 49% tokens and 5× the time per run, mostly for writing the contract (it was +76% before `start` and the shorter `SKILL.md`). The agents made no mistake without it, so these runs measured the cost and the absence of false VERIFIED, not extra detection. |
| Acceptance examples | `code.examples` passes only JSON values (numbers, strings, lists, objects). Dates, objects of the project's own classes and similar arguments need a test (`code.pytest`). |
| Red first | Opt-in (`omniproof red`), after `freeze` and before any file changes. It shows that a check *can* fail, not that it fails for the right reason. Results apply only to the contract version they ran on; after a re-freeze, run it again. A requirement about preserving behaviour must be marked `preserve`, or it is flagged. |
| Stop rule | `AUD-NO-PROGRESS` compares the set of blocking findings between consecutive runs. A fix that moves the failure to a different blocking finding counts as progress. `scope.paths` is a warning: it cannot know whether a change outside it was needed. |
| Non-Python projects | `code.command` works for any test runner via its exit code and output. Per-test regression tracking works with any runner that writes JUnit XML (jest-junit, gotestsum, cargo-nextest, Maven Surefire, Gradle…), through `"{junit}"` in the command or `regression.env`, or `regression.junit_xml`. Plain `go test` and `cargo test` write no JUnit, so they need gotestsum or cargo-nextest; runners outside `allowed_executables` must be added there. Mutation testing and public-API tracking remain Python-only. |

## Security model
- The runner is a **policy layer, not a sandbox.** It runs without a shell, uses an executable allowlist and a denylist
  (rm -rf, curl, pip/npm install, git push/reset…), a secret-free environment, timeouts and output caps. Tests still execute
  the project's own code with your user's permissions.
- **Tamper-evident, not tamper-proof.** The hash-chained ledger, the frozen contract and report digests detect edits.
  An agent with full disk access could still delete `.omniproof/` and re-run honestly from scratch. Re-running executes the
  real checks again, so it cannot manufacture a pass, but it can hide earlier failed attempts. Keep `.omniproof/report.md`
  in version control, or have CI run `omniproof run` independently, if that matters.
- `user-approved:` re-freeze reasons are text written by the agent. They make weakening visible, not impossible.
- Plugins are Python code. They load only from the project or the skill's `plugins/` folder. Review them like any dependency.

## Operational
- Mutation testing costs extra test runs (up to 6 mutants × 2 files by default). Large suites: lower
  `audit.mutation_max_mutants`, or set `mutation_probe: off` and add explicit `code.mutation` checks.
- Hashing walks the whole project except `workspace.ignore`. Add large data folders to that list.
- The run budget (`max_verify_runs`, default 8) counts runs in the ledger. Raise it in the config when needed.
- The benchmark is small (66 cases), uses simulated agent outputs and shares its author with the code. See `docs/BENCHMARK.md`.

## Next steps
1. The main blind spot remains a behaviour the agent never implemented and never tested: mutation testing cannot
   mutate code that is missing. Ideas: extract more example shapes from requests (tables, prose), and mutation
   operators for calls with arguments.
2. Mutation testing and public-API tracking for JavaScript/TypeScript, Go and Rust.
3. Optional network-enabled research verifier (opt-in), with domain allowlists.
4. An LLM-judge plugin for subjective requirements, clearly labelled `inferred`, never `observed`.
5. A larger benchmark written by independent authors, with live agent runs that also measure contract quality.
6. A CI mode that runs `omniproof run` on pull requests and comments the report.
