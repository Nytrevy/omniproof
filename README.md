# OMNIPROOF

[![CI](https://github.com/Nytrevy/omniproof/actions/workflows/ci.yml/badge.svg)](https://github.com/Nytrevy/omniproof/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Finds out what "done" means before an AI agent writes the code.**

Most agent work that comes back wrong was built well from a wrong guess. The remedy is to make the agent show you its guesses in one short message, while
they still cost one reply to fix. Two sentences are enough for that; the skill packages them.

![The agent lists four guesses, the user corrects two of them, and all 27 hidden tests pass; without the skill 21 of 27 did](demo/omniproof.gif)

| 96 real changes to 35 open source projects, Claude Haiku | Nothing | **Two sentences** | **The skill** |
|---|---|---|---|
| Hidden tests failing (mean per task) | 28.4% | **20.5%** | **19.7%** |
| Tasks fully right | 50 of 96 | **59 of 96** | **57 of 96** |
| Median cost | $0.018 | **$0.019** | **$0.027** |
| Median time | 119 s | **126 s** | **171 s** |

<sub>Judged by the maintainers' own tests, which the agents never saw. Sentences and skill both beat nothing (p = 0.007 and 0.01) and do not differ from each other (p = 0.77). On Claude Sonnet the skill made
no measurable difference. The user was simulated. [What this does and does not show](#benchmark).</sub>

## Start here: two sentences, nothing to install

Put this in the `CLAUDE.md` of your project (or in the file that your agent reads):

```
Before you write code, send me the signatures you plan and up to 8 examples (call -> result) of what the request leaves open, and ask which are wrong and what is missing.
Do not change or delete existing tests without asking the user first. If one contradicts the request, leave it and say so.
```

**Install the skill instead** if you want one of these:

- a shorter message to read: 144 words against 288 (median)
- silence on typos, renames and questions: it stayed out of all 12 trivial requests, on both models (not measured for the sentences)
- one command for all your projects, without editing a file
- [proof mode](docs/PROOF_MODE.md), for work that needs a record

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

The package has three parts. Most people need only the first:

| Part | What it does | When |
|---|---|---|
| **The skill** | agrees on names and examples first, then builds and tests them | features, fixes, behaviour changes |
| [Proof mode](docs/PROOF_MODE.md) | an engine checks every requirement and writes a tamper-evident report | money, security, or when someone needs a record |
| [Light mode](guard/README.md) | a hook that asks you before an existing test is weakened | projects whose tests matter, and in CI |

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

It matters: without it Claude sees the skill but hardly ever uses it on its own (0 of 12 real requests on Haiku, 1 of 12 on Sonnet). With the line it did in 11 and 12 of 12, and never on the
trivial ones. The plugin brings the line itself. Claude Code reads a project's `CLAUDE.md` only in a folder that you have trusted. We measured this in Claude Code only; in the other agents we
checked the folders against their documentation, not the behaviour.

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

**With real agents.** The table at the top. The tasks are commits from November and December 2026, drawn at random from Python libraries, HTTP services, databases and command-line tools, and JS/TS libraries, with the
maintainers' commit message as the request. Plan and decision rules were committed before the runs. Against nothing, the skill was better in 18 tasks, worse in 8 and equal in 70; the sentences 18, 7 and 71.

What to keep in mind:

- **The gain comes from your answers.** The simulated user was made to act busy: it corrected most of what was wrong, passed over some of it and often said "your call". No real users yet.
- **Claude Sonnet gained nothing measurable:** 18.8% of the hidden tests failed without the skill and 17.2% with it (40 tasks, p = 0.75).
- One run per task. The agents were told to use the skill, and got the sentences as a starting instruction ("the maintainer" instead of "me"), not through a `CLAUDE.md`.
- The skill costs about 1.5 times as much as nothing, the sentences about 1.1 times. On a task with one obvious outcome, skip both.

Plan, messages and every run: [benchmark/live/r12](benchmark/live/r12/README.md). Two earlier rounds with a user who knew every answer, on Python libraries, point the same way: 22.0% against 9.7% (115 tasks).
All rounds, including nine that mostly showed no benefit: [benchmark/live/RESULTS.md](benchmark/live/RESULTS.md).

**The proof-mode engine, on recorded work.** 66 hand-labelled cases with planted defects (bugs, wrong numbers, invented sources, weakened tests):

| | Without | **With proof mode** |
|---|---|---|
| Defects detected | 4.9% | **95.1%** |
| Correct work rejected | 0 of 25 | **1 of 25** |

We wrote these cases and tuned the engine on them, so 95.1% is an upper bound; the last blind run caught 77.8%. Method: [docs/BENCHMARK.md](docs/BENCHMARK.md).

## Limitations

- **It cannot know what you did not say and it did not ask.** 39 of the 96 tasks still came back incomplete.
- **It is no better than the two sentences** at getting the work right, and we measured no gain on Claude Sonnet.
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
