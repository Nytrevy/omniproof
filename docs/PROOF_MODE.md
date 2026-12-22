# Proof mode

The skill's second mode: a deterministic engine (Python, standard library only, no LLM tokens) that decides whether the work was proven. It gives you
a **record**: which requirement was proven, by what, and what was not. Ask for it in words: *"fix the bug in price.py and prove it"*.

**Use it when being wrong is expensive or someone needs the record.** In live runs it cost about 2.5× the tokens and 3.3× the time, and it did not make
the work itself more correct. What does is agreeing on the examples first, which the skill does in both modes.

Before an agent says "done", it has to:

1. turn the request into a **contract** of checkable requirements, with the user's answers to open questions,
   reviewed for weak criteria and frozen before the work starts; every check runs once **before** the work and
   should fail (red first, as in TDD);
2. let **independent verifiers** observe the result themselves: run tests, recompute numbers with Decimal,
   check quotes and citations against sources, inspect documents, validate skills, scan for secrets;
3. pass an **adversarial audit** that looks for reasons the result is wrong: mutation testing, claimed actions
   that never happened, vacuous tests, criteria weakened after the fact, stale or edited evidence, prompt injection;
4. pass a **regression check** against a snapshot taken before the work;
5. receive a **proof report**: `VERIFIED`, `PARTIALLY_VERIFIED` or `UNVERIFIED`, derived only from a hash-chained
   evidence ledger, with one next action: `STOP`, `FIX` (only the listed items) or `ESCALATE` to the user.
   `check-report` detects forged or stale reports.

What the agent says is recorded as `claimed` and **never** counts as proof. The engine spends no LLM tokens.

## See it in two minutes

```bash
python demo/run_demo.py
```

The request: *10% off orders above 100.00, rounded to cents, with three examples*. The "agent" delivers a fix and its
own test passes. OMNIPROOF still says no, and why:

```
OMNIPROOF UNVERIFIED  (run-001)
  NEXT: FIX — fix only the items below, then run again · 7 run(s) left
  R1     M FAILED      2/3 acceptance example(s) failed: total([[50, 2]]): expected 100.0, got 90.0; ...
```

The fix gave the discount at exactly 100.00 and forgot the rounding. After the correct fix: `VERIFIED`, `NEXT: STOP`.
The demo runs in a temporary folder and touches nothing else.

## Isn't this just acceptance criteria and TDD?

Mostly, yes, and that is the point. Acceptance criteria, executable specifications and TDD work; agents skip them.
OMNIPROOF is the part that makes them hold when an agent does the work:

| Practice | What an agent tends to do | What OMNIPROOF enforces |
|---|---|---|
| Clear requirements up front ("garbage in, garbage out") | starts coding on a vague request | `review` before the work: no check, file-exists "proof", checks that cannot fail, vague words, unanswered questions. `freeze` refuses the blocking ones; answers go in `decisions` |
| Acceptance criteria | rewrites them after seeing the result | criteria are frozen with a hash; weakening them is blocked |
| TDD (red, then green) | writes tests that already pass | `red` runs every check before the work; one that passes already is flagged |
| Executable examples | forgets them | `fn(x) -> y` in the request become `code.examples` checks |
| Knowing when to stop | declares done early, or keeps finding "one more thing" | each run ends with `STOP`, `FIX` (only these items) or `ESCALATE`; files outside `scope.paths` are flagged; a run that changes nothing escalates |

It does not replace a good conversation about requirements. An interview skill (such as grill-me) settles
*what* to build; OMNIPROOF records the answers, freezes them and checks the result against them.

## How it works

```
request ─► init ─► contract.json + tests test_r<N>_* ─► start (bind, review, baseline, red, freeze)
            ─► agent works ─► omniproof run ─┬─ verifiers (observe)
                                             ├─ regression guardian
                                             ├─ adversarial auditor
                                             └─► ledger ─► report
```

| Module | What it does |
|---|---|
| Requirement Intelligence | requirements, mandatory/optional, vague terms, missing information, category, verification level (`skip` / `light` / `full`) |
| Execution Planner | dependency graph, parallel layers, risk, steps needing authorization, attempt limits and escalation |
| Evidence Engine | append-only SHA-256-chained ledger; each record keeps the exact check, its hash, file hashes and duration |
| Verifiers | `code`, `calc` (including `csv_rows`, a column recomputed on every row), `research`, `document`, `skill`, `security`, plus plugins (example: `csv`) |
| Contract review | 8 rules on the criteria themselves, before the work; blocking ones stop the freeze |
| Adversarial Auditor | 43 documented rules and mutation testing on changed lines; it can block, never approve |
| Regression Guardian | per-test outcomes, removed or rewritten tests, removed public API (Python and JS/TS), deleted files |
| Proof Report | JSON and Markdown, digest, anti-forgery check, red-first result and the next action |

Details: [ARCHITECTURE.md](ARCHITECTURE.md).

## Commands

The skill runs these steps. To run them by hand in your project folder:

```bash
OP="python $HOME/.claude/skills/omniproof/scripts/omniproof.py"   # or: OP=omniproof  (after pip install .)
$OP init - <<'EOF'                                  # the request, verbatim -> .omniproof/contract.json (R1..Rn)
Add truncate(text, n) to textutils.py: truncate("abcdef", 3) -> "abc"
EOF
# write tests named after the requirement they prove: def test_r1_cuts_long_text(): ...  (they must fail now)
$OP start                                          # bind tests, review, baseline, red run, freeze: BEFORE the work
# ... do the work ...
$OP run                                            # verify, regression, audit, report, NEXT: STOP | FIX | ESCALATE
$OP check-report                                   # was the report forged or is it stale?
```

| Where | What |
|---|---|
| [skill/omniproof/examples/](../skill/omniproof/examples/) | complete contracts for code, finance, research, documents and skills |
| [reference/verifiers.md](../skill/omniproof/reference/verifiers.md) | every check type and its arguments |
| [reference/contract.md](../skill/omniproof/reference/contract.md) | the contract format and freeze rules |
| [config/omniproof.yaml](../skill/omniproof/config/omniproof.yaml) | every limit and policy you can configure |

## Status and exit codes

| Status | Exit code | Meaning |
|---|---|---|
| `VERIFIED` | 0 | every mandatory requirement has passing evidence the engine observed, and nothing blocking was found |
| `PARTIALLY_VERIFIED` | 1 | some mandatory requirements are proven, others are not |
| `UNVERIFIED` | 2 | none are proven, or there is no evidence (also used for invalid input) |
| refused | 3 | the security policy or the run budget stopped the verification |
| still running | 5 | only from `wait`: the `start`/`run` it waits for has not ended yet (call `wait` again) |

Each requirement shows VERIFIED, FAILED or UNVERIFIED with its evidence. Blocking findings say what to fix, and the
report always lists the **limitations** of the verification. Every rule is explained in
[reference/report.md](../skill/omniproof/reference/report.md).

## In CI (GitHub Actions)

Commit `.omniproof/contract.json` and `.omniproof/contract.lock.json` (and `baseline.json` for regression checks).
Each pull request then re-runs every check independently of the agent that did the work:

```yaml
permissions:
  contents: read
  pull-requests: write          # only for comment: "true"
jobs:
  omniproof:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: Nytrevy/omniproof@v0.6.0
        with:
          install: pip install -e .      # your project's test dependencies
          fail-on: PARTIALLY_VERIFIED    # or UNVERIFIED, or never
          comment: "true"
```

The report goes to the job summary (and the PR, with `comment`); `check-report` runs too, so a forged or stale
report fails the job.
