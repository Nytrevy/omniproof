# Light mode: lock the existing tests

One Python file, a Claude Code hook. It tells the agent one sentence (below) when the session starts, and asks you before an edit that makes
an existing test lose an assertion, an expected value, a case or itself. A change made through the terminal is seen right after it
happens: the agent is told to put the test back, and you are told if it does not. Adding tests is always free.

```bash
python guard/guard.py install --project /path/to/repo   # or --user for every project; `uninstall` removes it
python guard/guard.py diff origin/main                  # in CI: exit code 1 when a branch weakened an existing test
                                                        # (actions/checkout needs fetch-depth: 0)
```

As a plugin: `/plugin install omniproof-guard --marketplace Nytrevy/omniproof`. The hook runs in `sh` and in PowerShell, so Windows does not need Git Bash. To allow a change, approve the prompt or write
`guard allow tests/test_x.py` in the chat. On 1,320 commits of 12 open source projects it would have asked in 14%.

In our runs the lock never did better than the sentence alone, not even when the request demanded a fully green suite. Use it when you want a
guarantee that does not depend on the agent remembering, or the CI check.

## What we measured

On 14 real fixing commits whose request contradicts an existing test, agents rewrote the test in this many runs:

| | Nothing | One sentence | Light mode |
|---|---|---|---|
| Claude Haiku | 11 | **0** | 1 (a judging artefact: it only added an assertion) |
| Claude Sonnet | 10 | **0** | **0** |

The sentence: `Do not change or delete existing tests without asking the user first. If one contradicts the request, leave it and say so.`

Runs and method: [round 8](../benchmark/live/RESULTS.md).
