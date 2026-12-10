# Adding a verifier (plugin)

A verifier is a class with `check_<type>` methods. Each method observes the work itself and returns a `CheckResult`.
The engine records every result in the ledger as `observed` evidence under `source = "verifier:<name>"`.

## Minimal plugin
```python
# my_project/omniproof_plugins/http_routes.py
from omniproof.verifiers.base import FAIL, PASS, CheckResult, Verifier, need, str_list

class RoutesVerifier(Verifier):
    name = "routes"                      # unique; used as "verifier": "routes" in contracts
    categories = ("software",)
    description = "Declared HTTP routes exist in the router file."

    def check_declared(self, args, ctx):
        """Every route in `routes` appears in `file`. args: file, routes=[...]"""   # first line = docs
        (path,) = need(args, "file")                     # missing args -> status=error
        routes = str_list(args, "routes", required=True)  # validated list of strings
        p, text = ctx.read_file(path)                     # confined to the project; full text or `unverifiable`
        if p is None:
            return CheckResult(FAIL, f"{path} does not exist")
        missing = [r for r in routes if r not in text]
        fp = ctx.fingerprint([p])                         # lets the auditor detect stale evidence
        if missing:
            return CheckResult(FAIL, f"missing routes: {missing}", {"missing": missing}, fp)
        return CheckResult(PASS, f"{len(routes)} routes declared", {}, fp)

VERIFIERS = [RoutesVerifier()]
```
Enable it in `.omniproof/config.json`:
```json
{"plugins": ["omniproof_plugins/http_routes.py"]}
```
Then `omniproof verifiers` lists it, and contracts can use `{"verifier": "routes", "type": "declared", "args": {...}}`.
A complete, tested example lives in `skill/omniproof/plugins/csv_schema.py`. Plugins shipped in that folder are
enabled by name: `{"plugins": ["csv_schema"]}`.

## Rules every verifier must follow
1. **Observe, don't trust.** Read files, run commands through `ctx.runner.run(...)`, and recompute values. Never read the agent's claims.
2. **Return `unverifiable` when you can't decide.** Never return a pass by default.
3. **Fingerprint what you read** (`ctx.fingerprint([...])`) so stale evidence is caught.
4. **Use `ctx.path()`** for every path. It confines access to the project.
5. **Use `ctx.runner`** for every command. It applies the allowlist, the denylist, timeouts, environment scrubbing and redaction.
6. **No network** unless the plugin is explicitly opt-in and documented as such.
7. Raise `ArgError` (or use `need`, `str_list`, `opt_int`, `opt_float`) for bad arguments. `Verifier.run` turns
   `ArgError` and crashes into `error`, `PolicyError` into `error` with `data.policy`, and oversized input into
   `unverifiable`: never into `pass`. You do not need try/except in your checks.
8. Read files with `ctx.read(path)` or `ctx.read_file(rel)`, never a truncated read.
9. Add tests covering at least one pass and one fail (see `tests/test_verifiers.py`).

## Interface reference
- `VerifyContext`: `root`, `runner`, `config`, `path(rel)`, `rel(path)`, `read(path)`, `read_file(rel)`, `expand(globs)`, `fingerprint(paths)`.
- Argument helpers in `omniproof.verifiers.base`: `need(args, *keys)`, `str_list(args, key, required=False)`,
  `opt_int(args, key, default, minimum)`, `opt_float(args, key, default, minimum)`.
- `CheckResult(status, summary, data={}, files={})`, with `status` in `pass | fail | error | unverifiable`.
- `data` is stored redacted in the ledger. Keep it small (counts, first hits), not whole files.
