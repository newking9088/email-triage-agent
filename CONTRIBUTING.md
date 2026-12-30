# Contributing

Use fictional email only, in issues, tests, and screenshots. Report security problems privately, as described in the [security policy](SECURITY.md).

## How work moves

1. Open an [issue](../../issues) with the bug or feature template. Say how you will know it works.
2. A maintainer labels it and, if it is planned, adds it to a [milestone](../../milestones) and the [project board](../../projects).
3. Create a branch from `main`. Outside contributors use a fork.
4. Open a [pull request](../../pulls) and fill in the template. Write `Closes #<issue number>` so that merging closes the issue.
5. [CI](../../actions) runs lint, the tests, and a Docker build. `main` accepts changes only through a pull request that passes.
6. A maintainer merges it, and the branch is deleted.
7. Changes reach users in a [release](../../releases). See [Releasing](docs/releasing.md).

## Link a pull request to its issue

Put a closing keyword in the pull request description. The issue closes when the change reaches `main`.

- Use `Closes`, `Fixes`, or `Resolves`, followed by the issue number: `Closes #27`.
- Repeat the keyword for each issue: `Closes #24, closes #25`.
- For partial work, write `Refs #27`, which links without closing.
- A keyword in the title does not count.

## Set up

You need Docker, [uv](https://docs.astral.sh/uv/), and Python 3.11 to 3.13. The [quick start](README.md#quick-start) runs the app, and [Development](README.md#development) runs the checks.

## What a good change includes

- A test that fails without the change.
- A line under `Unreleased` in [CHANGELOG.md](CHANGELOG.md), if someone running the project would notice.
- Updated docs, and a [decision record](docs/decisions/README.md) if you change how the system is designed.
- A new [evaluation](README.md#evaluation) run, if you change prompts, the model, or retrieval. Put the results in the pull request.
- A short commit message that starts with a verb, such as `Add a per-sender limit`.

## Labels

| Label | Used for |
|---|---|
| `bug` | Something does not work as documented |
| `enhancement` | A new feature or an improvement |
| `security` | Safety, privacy, or access control |
| `observability` | Traces, metrics, logs, and dashboards |
| `evaluation` | Model quality and how it is measured |
| `documentation` | Docs only |

The [glossary](docs/glossary.md) explains the terms used in issues and code.
