# Publishing to PyPI

The package is the proof-mode engine: the `omniproof` command. It is called `omniproof-skill` there, because `omni-proof` is an unrelated project. The skill itself is installed as a plugin or from a clone, see the [README](../README.md).

Once, by the owner of the project, signed in to PyPI: under **Your account > Publishing**, add a pending publisher for GitHub.

| Field | Value |
|---|---|
| PyPI project name | `omniproof-skill` |
| Owner | `Nytrevy` |
| Repository name | `omniproof` |
| Workflow name | `publish.yml` |
| Environment name | `pypi` |

Then, for each version: **Actions > publish to PyPI > Run workflow**, with the version in `pyproject.toml`. A GitHub release is not needed. A version on PyPI can never be replaced, only followed by a new one.
