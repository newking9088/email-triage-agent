# How I run this repository

Each change should be traceable from the reason for it to the release that shipped it:

```mermaid
flowchart LR
    I["Issue<br/>why, and how to tell it works"] --> M["Milestone and board<br/>when"]
    M --> P["Pull request<br/>what changed, how it was checked"]
    P --> C["CI<br/>must pass"]
    C --> R["Release<br/>what users get"]
```

These practices started with version 0.1.0 on December 29, 2026. Earlier commits predate them.

## Look here

| To see | Go to |
|---|---|
| What is planned, and why | [Issues](../../../issues) and [milestones](../../../milestones) |
| What is in progress | [Project board](../../../projects) |
| How changes are reviewed | [Pull requests](../../../pulls) |
| What protects `main` | [Rules](../../../rules) |
| What shipped | [Releases](../../../releases) and the [changelog](../CHANGELOG.md) |
| Why the system is built this way | [Architecture](architecture.md) and [decision records](decisions/README.md) |
| How quality is measured | [Evaluation](../README.md#evaluation) |
| How security is handled | [Security policy](../SECURITY.md) |

## Conventions

| Item | Convention | Example |
|---|---|---|
| Issue title | The outcome, starting with a verb | `Limit how many emails one sender can submit` |
| Issue body | The problem, then `Done when:` with a check | |
| Milestone | The release it ships in | `v0.2.0` |
| Board | One for the repository | `Email triage roadmap` |
| Board columns | Backlog, Ready, In progress, In review, Done | |
| Branch | The issue number and a short name | `24-trace-web-requests` |
| Pull request | One change, linked with `Closes #<number>` | `Closes #24` |
| Tag and release | `vX.Y.Z`, matching `pyproject.toml` | `v0.1.1` |

## From issue to release

1. I write the issue, with a label and a way to tell it is done.
2. If it is planned, I add it to a milestone and move it to **Ready** on the board.
3. I create the branch and move the card to **In progress**.
4. I open a pull request with `Closes #<number>`. The template asks what changed and how it was checked.
5. CI must pass. Merging closes the issue.
6. When the milestone is done, I [release](releasing.md) it and close the milestone.

## How the repository is set up

To repeat this elsewhere:

| Setting | Where | Value |
|---|---|---|
| Issue and pull request templates | `.github/` | Bug, feature, and pull request |
| CI | `.github/workflows/ci.yml` | Lint, tests, and a Docker build |
| Rule for `main` | Settings, Rules, Rulesets | Pull request and `test` check required, no bypass |
| Delete merged branches | Settings, General | On |
| Security | Settings, Advanced Security | Private reporting, Dependabot alerts, secret scanning with push protection, CodeQL |
| Release | `.github/workflows/release.yml` | A tag publishes the image and the release notes |

## What this does not show

I maintain this repository alone, so there is no review by a second person, and `main` requires no approval. In a team, I would require one.
