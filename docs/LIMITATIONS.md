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
| Mutation operators | Inside functions: comparison, arithmetic, boolean, `not`, `return`, integer/boolean constants, removal of argument-less normaliser calls (`.lower()`, `.upper()`, `.strip()`, `.lstrip()`, `.rstrip()`, `.casefold()`, `.title()`, `.capitalize()`), integer slice bounds ±1, and non-empty string constants (messages, docstrings, f-strings, format strings and dict keys are skipped). Mutation measures the tests on the code that **exists**: a call the agent forgot to write (the `h2-pal-case-bug` pattern) produces no mutant, so only `code.examples` catches it. Calls with arguments and other method calls are not removed. JavaScript/TypeScript get a smaller, text-based set (comparisons, `&&`/`\|\|`, spaced arithmetic, `return true/false`, dropped `.toLowerCase()`/`.trim()`…) on masked source, so strings, comments and templates are never mutated; it is less precise than the Python AST mutator. Go and Rust: none. A survivor that is truly equivalent (e.g. `<` vs `<=` on a continuous tax bracket) can be declared in `claims.equivalent_mutants` with the line and a reason: only boundary flips and constant shifts on the declared lines are accepted, and it turns a warning into info, never lifts a block. |
| Edited existing tests | Blocked when a pre-existing test loses or changes an assertion (`REG-REWRITTEN-ASSERTIONS`), unless the frozen contract lists it in `allowed_test_edits`. Edits that keep every assertion but change the setup (e.g. the input data) are only `info`. A test that was **new and failing** before the work and whose expected value the agent corrected (same number of assertions or more) is a warning, `REG-ACCEPTANCE-CORRECTED`, that shows the old and new values for the user to check: the engine cannot tell an arithmetic fix from a convenient one. Python test files only. |
| Research | Offline by default. With `network.link_check: true` remote links are checked for **existence only** (HEAD/GET, redirects re-checked, private and loopback addresses refused, at most `max_links`); the page content is not read, so a live link does not ground a claim, and a DNS answer can change between the check and the request. Otherwise remote URLs are `unverifiable`. Only local copies ground claims. Paraphrases are checked through numbers, quotes and keywords, not meaning. Ambiguous separators such as "1,150" are parsed the same way on both sides. Consistent, but "1,150" vs "1.15" cannot be told apart. |
| Content / creativity | Tone, persuasiveness and style have no objective verifier. Declare them `none`; they stay UNVERIFIED. |
| Automation side effects | Only local outputs and exit codes are observed. Effects on external systems (emails sent, APIs called) are not. |
| Security | Static patterns (secrets, dangerous calls, unpinned dependencies, injection phrases). Finding nothing is not proof of security. |
| Prompt-injection detection | Regex heuristics in English and Portuguese, run on the text and on a normalised copy (invisible characters and Unicode tag characters removed, NFKC, common Cyrillic/Greek look-alikes mapped, spaced-out letters joined, base64 chunks decoded). Paraphrased injections still pass. Precision is tested on a small corpus. Forgery phrases inside quotes become warnings, so an attacker who wraps a directive in quotes gets a warning, not a block. |
| Requirement Intelligence | Keyword heuristics. They surface vague terms and missing information, but do not *understand* the request. The agent writes the real contract. Its tests named `test_r<N>_*` are bound to requirement R<N> by `start`, and the sentence that introduces a numbered list is kept as the task, not as a requirement. Acceptance examples are drafted as `code.examples` only when written as a call with literal arguments (`fn("Aba") -> True`, `fn(10) == 20`, `fn("") raises ValueError`); examples described in prose ("an empty string should fail") are not extracted, and the file is only filled in when the request names exactly one `.py` file or the clause names it. |
| Contract review | It catches the *shape* of weak criteria (no check, structural-only, a command that cannot fail, vague words, examples in the request left unused, open questions with no recorded answer). It cannot tell whether a well-formed check tests the right thing, or whether the user's answers in `decisions` are what the user really meant. A fully forgotten requirement is invisible to it. |
| Cost with real agents | In live runs on three hard tasks (12, 12 and 14 rules; 9 runs per side, Haiku, latest version) the skill added about 40% tokens and 4–5× the time per run, mostly for writing a test per rule. The agents made no mistake without it, so these runs measured the cost and the absence of false VERIFIED, not extra detection. Matching the no-skill token count is not possible while the agent also writes the tests that prove each rule. |
| Acceptance examples | `code.examples` passes only JSON values (numbers, strings, lists, objects). Dates, objects of the project's own classes and similar arguments need a test (`code.pytest`). |
| Red first | Part of `start`: every check runs before the freeze. A requirement whose checks already pass is either about keeping behaviour (its text says "continua", "mantém", "still", "unchanged"…, and `start` marks it `preserve`) or `start` refuses to freeze until the test checks the new behaviour. `omniproof red` still exists, after `freeze` and before any file changes. It shows that a check *can* fail, not that it fails for the right reason. Results apply only to the contract version they ran on; after a re-freeze, run it again. A requirement about preserving behaviour must be marked `preserve`, or it is flagged. |
| Stop rule | `AUD-NO-PROGRESS` compares the set of blocking findings between consecutive runs. A fix that moves the failure to a different blocking finding counts as progress. `scope.paths` is a warning: it cannot know whether a change outside it was needed. |
| Non-Python projects | `code.command` works for any test runner via its exit code and output. Per-test regression tracking works with any runner that writes JUnit XML (jest-junit, gotestsum, cargo-nextest, Maven Surefire, Gradle…), through `"{junit}"` in the command or `regression.env`, or `regression.junit_xml`. Plain `go test` and `cargo test` write no JUnit, so they need gotestsum or cargo-nextest; runners outside `allowed_executables` must be added there. Mutation testing and public-API tracking cover Python and JavaScript/TypeScript (exports: ES, `export {a as b}`, CommonJS). With no `regression.command`, JS projects run `npm test` when `package.json` has a real test script, else `node --test` with its JUnit reporter. Go and Rust: per-test regression only, through JUnit. |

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

| Per-row calculations | `calc.csv_rows` recomputes a column on every row (`let`, `join`, `where`, `x if cond else y`). Expressions are arithmetic only: no functions beyond the calc whitelist, no string operations. |

## Next steps
1. A behaviour the agent never implemented and never tested is still the main blind spot: mutation can only change
   code that exists. Acceptance examples and per-requirement tests are the defence; drafting them from prose is next.
2. Live runs where the agent really fails: every live task so far was solved by Haiku even without the skill, so the
   live evidence shows cost and the absence of false VERIFIED, not extra detection.
3. Mutation testing for Go and Rust.
4. An LLM-judge plugin for subjective requirements, clearly labelled `inferred`, never `observed`.
5. A larger benchmark written by independent authors.
6. A CI mode that runs `omniproof run` on pull requests and comments the report.
