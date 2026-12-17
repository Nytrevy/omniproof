# Verifiers and check types

`omniproof verifiers` prints this list straight from the code. A check is written as
`{"verifier": "<name>", "type": "<type>", "args": {...}}`. Paths are relative to the project root;
paths that leave the root are refused.

Contents: code · calc · research · document · skill · security · none · plugins

## code (software, automation)
| type | args | proves |
|---|---|---|
| `pytest` | `args` (list), `min_tests`=1, `allow_skipped`=false, `cwd`, `timeout` | tests **executed** and passed (JUnit parsed; 0 tests or skipped tests = fail) |
| `suite` | none | every test that passed before the work still passes, read from the regression run `run` already does (**no second run of the suite**). Use it for "existing tests keep passing" (`init` drafts it). A test skipped before the work and still skipped is not a failure; `pytest` with no `allow_skipped` counts every skip |
| `command` | `cmd` (list), `expect_exit`=0, `stdout_contains`, `stdout_not_contains`, `stdout_regex`, `cwd`, `timeout` | a command behaves as expected (e.g. CLI output) |
| `examples` | `path`, `function`, `cases` = [{`args`, `kwargs`, `expect` or `raises`}], `tolerance`=0, `timeout` | the function meets acceptance examples fixed in the contract, **independent of the agent's tests**. Top-level functions with JSON arguments only: for methods, dates or objects use `pytest` |
| `mutation` | `source`, `cmd`, `max_mutants`=6, `min_kill_ratio`=0.5, `timeout` (per test run) | the tests catch faults injected into `source`: flipped comparisons and operators, `return None`, changed constants, removed `.lower()`/`.strip()`-style calls, slice bounds ±1, emptied strings |
| `file_exists` | `path`, `min_bytes`=1 | *structural only* |
| `file_contains` | `path`, `text` or `regex`, `absent`=false | *structural only* |
| `python_syntax` | `paths` (globs) | files parse (*structural*) |
| `python_symbol` | `path`, `name`, `kind`=any/function/class | symbol defined (*structural*) |

```json
{"verifier": "code", "type": "pytest", "args": {"args": ["tests/test_slug.py"], "min_tests": 3}}
{"verifier": "code", "type": "command", "args": {"cmd": ["python", "cli.py", "--json"], "stdout_regex": "^\\{"}}
{"verifier": "code", "type": "examples", "args": {"path": "strs.py", "function": "is_palindrome",
  "cases": [{"args": ["Aba"], "expect": true}, {"args": ["abc"], "expect": false}]}}
```

## calc (calculation, finance)
Decimal arithmetic, never float. Rates are fractions (`0.015`) or strings with `%` (`"1.5%"`).
The claim is either a literal `claimed` or extracted from the produced file with `claim_file` + `claim_regex`
(exactly one capture group). `tolerance` is absolute (`"0.05"`); `rel_tolerance` is relative to the computed value
(`"0.001"` = 0.1%). If neither is given, the tolerance comes from the precision of the claim
(`"1.234,56"` → ±0.005).

| type | args |
|---|---|
| `expression` | `expr` (+ - * / ** % // abs round min max sqrt sum `round_half_up`), `vars`. `round` ties to even like Python (2.665 → 2.66); use `round_half_up` for commercial rounding. Division by zero or overflow → `error` |
| `compound_interest` | `principal`, `rate` (per period, > -100%), `periods` (whole number ≥ 0), `contribution`=0 |
| `loan_payment` | `principal`, `rate`, `periods` (whole number ≥ 1; Price/PMT installment) |
| `csv_aggregate` | `path`, `column`, `op` sum/mean/min/max/count/invalid (`invalid` = rows whose value is not a number), `where`, `delimiter`, `locale` |
| `csv_rows` | `path`, `expr`, `column`, `let`={name: expr, in order}, `join`={`path`, `on`}, `tolerance`=0.005, `where`, `min_rows`=1, `delimiter`, `locale`: every row recomputed (per-row tax, totals, conversions); columns become variables (non-identifier characters → `_`); `join` brings columns from an input CSV by key; expressions accept `x if cond else y`. Example (payroll): `{"calc.csv_rows": {"path": "folha.csv", "join": {"path": "dados/func.csv", "on": "id"}, "let": {"b": "bruto - inss - 190*dependentes", "ir": "round_half_up(max(0 if b <= 2400 else b*0.075 - 180, 0), 2)"}, "expr": "ir", "column": "ir"}}` |
| `csv_group` | `path`, `group_by`, `column`, `claim_file`, `op`=sum (sum/mean/min/max/count), `order` desc/asc, `tolerance`=0.005, `where`, `delimiter`, `locale`: one check for a whole "total per group" table; each group's line in `claim_file` must show its recomputed value |

```json
{"verifier": "calc", "type": "csv_aggregate",
 "args": {"path": "vendas.csv", "column": "valor", "op": "sum",
          "claim_file": "relatorio.md", "claim_regex": "Total:\\s*R\\$\\s*([\\d.,]+)"}}
```

## research (offline)
| type | args | proves |
|---|---|---|
| `quote` | `quote`, `source` | the quoted passage exists in the local source |
| `claim` | `claim`, `source`, `keywords` | every number and keyword in the claim appears in the source |
| `claims_file` | `document`, `sources` (list) | every sentence of the document with a number or a multiplier word (doubled, tripled, halved…) is backed by the sources; code blocks ignored |
| `citations` | `document`, `min_citations`=1, `allow_remote_unverified`=false | no placeholder or malformed URLs; local targets exist; remote URLs → `unverifiable` |

## document
| type | args |
|---|---|
| `sections` | `path`, `required` (headings), `ordered`=false. Lines starting with `#` inside code blocks are not headings |
| `length` | `path`, `min_words`, `max_words` |
| `list_items` | `path`, `exact` / `min` / `max`, `each_matches` (regex every item must match, e.g. a citation format) |
| `no_placeholders` | `path` (globs), `extra` (regexes), `ignore_code`=false: TODO, TBD, FIXME, lorem ipsum, [insert…], {{var}} |
| `links` | `path`: relative Markdown links, images and reference definitions resolve (`%20` decoded, `?query`/`#anchor` ignored, code blocks skipped) |
| `json` | `path`, `required_keys` (dot paths), `types` {key: list/dict/str/number/bool/null} |

## skill
| type | args |
|---|---|
| `skill` | `path` (skill folder), `portable`=false: frontmatter on line 1; `name` ≤64 chars, lowercase/digits/hyphens, no "anthropic"/"claude"; `description` 1–1024 chars, no XML; body <500 lines; referenced files exist |

## security
| type | args |
|---|---|
| `secrets` | `paths`: AWS/GitHub/Slack/OpenAI-style keys, private keys, JWTs, `password = "..."` |
| `dangerous_calls` | `paths`, `allow`: eval/exec/os.system/os.exec*/pickle/marshal/`shell=True`/unsafe `yaml.load`; import aliases resolved (`import subprocess as sp`, `from os import system`) |
| `deps_pinned` | `path`: requirements*.txt (`==`; no wildcards; `-e` and VCS/URL lines need a commit or hash) or package.json (exact versions). Other formats → `unverifiable` |
| `injection` | `paths`: prompt-injection or verdict-forgery text |

## Errors and limits (all verifiers)
- Bad or missing arguments → `error` ("bad arguments: …"). Paths outside the project → `error` (security policy).
- A file larger than `limits.max_read_bytes` (5 MB) → `unverifiable`: files are never checked truncated.
- `timeout` in a check can shorten the command timeout, never extend it past `limits.command_timeout_s`. The whole test suite (baseline and `run`) has its own limit, `regression.timeout_s` (default 900 s); when it runs out, `start` says so instead of losing the per-test results silently.

## none
`{"verifier": "none", "reason": "tone of voice has no objective check"}`: an honest declaration.
The requirement stays UNVERIFIED and is listed under limitations.

## Plugins
A plugin is a `.py` file that defines `VERIFIERS = [MyVerifier()]`. List it under `plugins` in
`.omniproof/config.json`: a project file by its path (`"tools/my_plugin.py"`), or a plugin shipped in this skill's
`plugins/` folder by its name. Plugins from anywhere else are refused. How to write one: `docs/ADDING_VERIFIERS.md`
in the repository.

### csv (shipped plugin: enable with `{"plugins": ["csv_schema"]}`)
| type | args |
|---|---|
| `schema` | `path`, `columns` (required headers), `numeric` (columns that must parse as numbers), `min_rows`=1, `delimiter` (auto `,` or `;`) |

### judge (shipped plugin: enable with `{"plugins": ["judge"]}`)
A model's opinion on a subjective requirement (tone, clarity). Recorded as **inferred** evidence: a PASS leaves the
requirement UNVERIFIED with the opinion shown; a FAIL marks it FAILED. It can hold work back, never approve it.
Nothing is called unless you configure `"judge": {"command": [..., "{prompt}" or "{prompt_file}"]}` and allow the
executable in `runner.allowed_executables`. A hosted model receives the document (secrets are redacted first).

| type | args |
|---|---|
| `rubric` | `path`, `rubric`, `command` (else `judge.command`), `timeout` |
