# OMNIPROOF

[![CI](https://github.com/Nytrevy/omniproof/actions/workflows/ci.yml/badge.svg)](https://github.com/Nytrevy/omniproof/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**A Claude Code skill that finds out what "done" means before the code is written.**

Most agent work that comes back wrong was built well from a wrong guess. OMNIPROOF makes the agent show you its guesses in one short message, while
they still cost one reply to fix.

| 115 real changes to open source projects, Claude Haiku | Without the skill | **With the skill** |
|---|---|---|
| Hidden tests failing (mean per task) | 22.0% | **9.7%** |
| Tasks fully right | 71 of 115 | **90 of 115** |
| Tasks where an old test broke | 3 | **3** |
| Median cost | $0.012 | **$0.018** |
| Median time | 54 s | **94 s** |

<sub>Judged by the maintainers' own tests, which the agents never saw. Two rounds together (p = 0.0002, paired by task); the second alone showed a smaller gain that could be chance. The user was simulated: it knew
the wanted result and always replied.
[What this does and does not show](#benchmark).</sub>

## What it is

click's maintainers asked that `style()` *"no longer silently drop the 256-color index 0 (black)"* and *"now validate color arguments"*. Before touching the code, the agent sent
(a tuning run, shortened):

```
Names: style(text, fg=None, bg=None, ...): signature unchanged.
1. style('x', fg=0)      -> black, no longer dropped
2. style('x', fg=256)    -> ValueError
3. style('x', fg='nope') -> TypeError (as today)
4. style('x', fg='')     -> TypeError
Which lines are wrong, and what did I leave out?
```

The reply: 3 and 4 should be `ValueError`, and `True` and `False` must raise too. Every line became a test, and all 38 hidden tests passed. Without the message, 36 of them failed.

Three parts. Most people need only the first:

| Part | What it does | When |
|---|---|---|
| **The skill** | agrees on names and examples first, then builds and tests them | features, fixes, behaviour changes |
| [Proof mode](docs/PROOF_MODE.md) | an engine checks every requirement and writes a tamper-evident report | money, security, or when someone needs a record |
| [Light mode](guard/README.md) | a hook that asks you before an existing test is weakened | projects whose tests matter, and in CI |

**Rather not install anything?** Two sentences in your `CLAUDE.md` give most of the benefit. We measured them too:

```
Before you write code, send me the signatures you plan and up to 8 examples (call -> result) of what the request leaves open, and ask which are wrong and what is missing.
Do not change or delete existing tests without asking the user first. If one contradicts the request, leave it and say so.
```

The first did as well as the skill in the first round (7.6% failing against 5.9%, p = 0.58); the second round did not test it. The skill asks in half the words (120 against 243) and stays quiet on trivial edits.

## Installation

The skill itself is plain instructions and needs nothing. Proof mode and light mode need Python 3.9+; without it, the installers say so and install the skill anyway.

**As a Claude Code plugin**, the easiest way (Claude Code 2.1.275 or later; the skill is then `/omniproof:omniproof`):

```
/plugin install omniproof --marketplace Nytrevy/omniproof
```

**From a clone**, for Claude Code and other agents:

```bash
git clone https://github.com/Nytrevy/omniproof.git
cd omniproof
```

| System | Personal (all projects) | One project only |
|---|---|---|
| Windows (PowerShell) | `.\install.ps1` | `.\install.ps1 -Project C:\path\repo` |
| macOS / Linux | `./install.sh` | `./install.sh /path/to/repo` |

| Option | Effect |
|---|---|
| `--skill-only` / `-SkillOnly` | copies `SKILL.md` alone, without proof mode |
| `FORCE=1` / `-Force` | replaces an existing installation; without it nothing is overwritten |
| `--target` / `-Target` | which agent, see below; the default is `claude` |

| Target | Skill folder, in the project or your home folder | The reminder goes in |
|---|---|---|
| `claude` | `.claude/skills/` | `CLAUDE.md` |
| `agents` (Codex and others) | `.agents/skills/` | `AGENTS.md` |
| `gemini` (Gemini CLI, Antigravity) | `.agents/skills/` | `GEMINI.md` |
| `cursor` | `.cursor/skills/` | `AGENTS.md` |

`agents` and `gemini` share one folder, so one installation serves both. **Then add this line to the file in the last column** and start a new session:

```
Before you write code for a request that adds or changes behaviour (feature, bug fix, validation), invoke the omniproof skill. Not for typos, renames, docs or questions.
```

It matters: without it Claude sees the skill but does not use it on its own (0 of 6 requests in our check; 5 of 6 with the line, and never on the trivial ones). The plugin
brings the line itself. We measured this in Claude Code only; in the other agents we checked the folders against their documentation, not the behaviour.

## Usage

Just work: Claude uses the skill when a request changes behaviour. You can also type `/omniproof`. Then:

1. Read the numbered lines and answer only the wrong ones: *"3: ValueError. Rest is fine."* "Your call" is a valid answer.
2. The agent builds, turns each line into a test, and ends with the list of lines, the test that proves each, and what it assumed.
3. For a record, add "and prove it". That starts [proof mode](docs/PROOF_MODE.md).

## How it works

- **It asks for guesses, not doubts.** Agents do not notice that they are guessing. Told to "ask if something is open", they asked in 22 of 55 tasks; told to list
  what they had to guess, they asked in all of them.
- **Examples, not questions.** A wrong line is quicker to spot than an open question is to answer.
- **One message, at most 8 lines and 150 words.** Edge values, errors, defaults and sibling functions first, since that is where readings differ.
- **Small.** About 490 tokens, read once per task. Proof mode's instructions load only when it is used.

## Reading the report

Only proof mode writes one, `.omniproof/report.md`:

| Status | Meaning |
|---|---|
| `VERIFIED` | every mandatory requirement has passing evidence that the engine observed itself |
| `PARTIALLY_VERIFIED` | some are proven, others are not |
| `UNVERIFIED` | none are proven, or there is no evidence |

It ends with one next action (`STOP`, `FIX` or `ESCALATE`) and always lists what was not checked. Exit codes and rules: [docs/PROOF_MODE.md](docs/PROOF_MODE.md).

## Benchmark

**The skill, with real agents.** The table at the top. The tasks are commits drawn at random from open source projects (attrs, click, Jinja, packaging and others), with the maintainers'
commit message as the request. Plans and decision rules were committed before the runs. The skill was better in 29 tasks, worse in 6, equal in 80.

| Hidden tests failing | Without | **With** | |
|---|---|---|---|
| First round, 55 tasks | 25.7% | **5.9%** | p = 0.0001 |
| Second round, 60 new tasks | 18.6% | **13.2%** | p = 0.20, not conclusive |

In both rounds about half of the tasks that the agent got wrong alone came out right with the skill (13 of 21, then 11 of 23). In the second it also spoiled 4 that were
right without it, against 1 in the first. We added the rounds up after seeing both.

What to keep in mind:

- **The gain comes from your answers.** The simulated user always replied and always knew the result. In 5 runs of the first round whose reply came too late,
  the result was no better than without the skill.
- One model, one run per task and arm. No real users yet. The agents were told to use the skill. A third round with a less helpful user, a second model, HTTP services and JS/TS is
  [registered but not run](benchmark/live/r12/README.md).
- Cost is about 1.5× and time 1.8×. On a task with one obvious outcome, skip the skill.

Everything, including nine earlier rounds that mostly showed no benefit: [benchmark/live/RESULTS.md](benchmark/live/RESULTS.md). Plans, messages and runs:
[first round](benchmark/live/ask/README.md), [second round](benchmark/live/ask2/README.md).

**The proof-mode engine, on recorded work.** 66 hand-labelled cases with planted defects (bugs, wrong numbers, invented sources, weakened tests):

| | Without | **With proof mode** |
|---|---|---|
| Defects detected | 4.9% | **95.1%** |
| Correct work rejected | 0 of 25 | **1 of 25** |

We wrote these cases and tuned the engine on them, so 95.1% is an upper bound; the last blind run caught 77.8%. Method: [docs/BENCHMARK.md](docs/BENCHMARK.md).

## Limitations

- **It cannot know what you did not say and it did not ask.** 25 of the 115 tasks still came back incomplete.
- **Proof mode proves the contract, nothing more.** It adds a record; it has not made work more correct in live runs.
- **Proof mode is a policy layer, not a sandbox.** Go and Rust support and prompt-injection detection are experimental.

Full list: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Contributing

```bash
python -m pip install pytest pyyaml
python -m pytest tests -q              # full test suite
python benchmark/run_benchmark.py      # the fixed benchmark -> benchmark/results/SUMMARY.md
```

CI also runs proof mode on this repository (`dogfood/contract.json`). Rules: [CONTRIBUTING.md](CONTRIBUTING.md). Never edit a benchmark case to improve a number.

## License

MIT. See [LICENSE](LICENSE). Security policy: [SECURITY.md](SECURITY.md). Changes: [CHANGELOG.md](CHANGELOG.md). Internals: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
