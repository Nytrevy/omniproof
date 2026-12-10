# Verifiers and check types

`omniproof verifiers` prints this list straight from the code. A check is written as
`{"verifier": "<name>", "type": "<type>", "args": {...}}`. Paths are relative to the project root;
paths that leave the root are refused.

Contents: code · calc · research · document · skill · security · none · plugins

## code (software, automation)
| type | args | proves |
|---|---|---|
| `pytest` | `args` (list), `min_tests`=1, `allow_skipped`=false, `cwd` | tests **executed** and passed (JUnit parsed; 0 tests or skipped tests = fail) |
| `command` | `cmd` (list), `expect_exit`=0, `stdout_contains`, `stdout_not_contains`, `stdout_regex`, `cwd`, `timeout` | a command behaves as expected (e.g. CLI output) |
| `examples` | `path`, `function`, `cases` = [{`args`, `kwargs`, `expect` or `raises`}], `tolerance`=0 | the function meets acceptance examples fixed in the contract, **independent of the agent's tests** |
| `mutation` | `source`, `cmd`, `max_mutants`=6, `min_kill_ratio`=0.5 | the tests catch faults injected into `source` |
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
(exactly one capture group). If no `tolerance` is given, it comes from the precision of the claim
(`"1.234,56"` → ±0.005).

| type | args |
|---|---|
| `expression` | `expr` (+ - * / ** % // abs round min max sqrt sum), `vars` |
| `compound_interest` | `principal`, `rate` (per period), `periods`, `contribution`=0 |
| `loan_payment` | `principal`, `rate`, `periods` (Price/PMT installment) |
| `csv_aggregate` | `path`, `column`, `op` sum/mean/min/max/count, `where`, `delimiter`, `locale` |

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
| `claims_file` | `document`, `sources` (list) | every sentence of the document that has a number is backed by the sources |
| `citations` | `document`, `min_citations`=1, `allow_remote_unverified`=false | no placeholder or malformed URLs; local targets exist; remote URLs → `unverifiable` |

## document
| type | args |
|---|---|
| `sections` | `path`, `required` (headings), `ordered`=false |
| `length` | `path`, `min_words`, `max_words` |
| `no_placeholders` | `path` (globs), `extra` (regexes): TODO, TBD, FIXME, lorem ipsum, [insert…], {{var}} |
| `links` | `path`: relative Markdown links resolve |
| `json` | `path`, `required_keys` (dot paths), `types` {key: list/dict/str/number/bool} |

## skill
| type | args |
|---|---|
| `skill` | `path` (skill folder), `portable`=false: frontmatter on line 1; `name` ≤64 chars, lowercase/digits/hyphens, no "anthropic"/"claude"; `description` 1–1024 chars, no XML; body <500 lines; referenced files exist |

## security
| type | args |
|---|---|
| `secrets` | `paths`: AWS/GitHub/Slack/OpenAI-style keys, private keys, JWTs, `password = "..."` |
| `dangerous_calls` | `paths`, `allow`: eval/exec/os.system/pickle/`shell=True`/unsafe `yaml.load` |
| `deps_pinned` | `path`: requirements.txt `==` / package.json exact versions |
| `injection` | `paths`: prompt-injection or verdict-forgery text |

## none
`{"verifier": "none", "reason": "tone of voice has no objective check"}`: an honest declaration.
The requirement stays UNVERIFIED and is listed under limitations.

## Plugins
See `docs/ADDING_VERIFIERS.md` in the repository. A plugin is a `.py` file that defines
`VERIFIERS = [MyVerifier()]` and is listed under `plugins:` in the config.
