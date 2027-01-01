# Changelog

Changes you would notice as someone who runs this project. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). See [Releasing](docs/releasing.md) for what each version number means here.

## [Unreleased]

### Added

- `uv run demo.py` starts the app with five sample emails. It needs no key, because a stand-in answers in place of the model.
- `WEB_PORT`, `MAILBOX_PORT`, and `ENV_FILE` change the ports and the settings file of the Compose stack.
- A contributing guide, a glossary, and a description of how the repository is run.

## [0.1.2] - 2026-12-29

### Security

- Upgraded dependencies with published security advisories, including `anyio`, `certifi`, `urllib3`, and `langgraph-sdk` in the container image. `orjson`, which had no fixed version, is no longer installed. ([#27](../../issues/27))

LangGraph moved from 1.2 to 1.3 and LangSmith from 0.16 to 0.18. An email paused before the upgrade resumed and was sent. The evaluation was not rerun.

## [0.1.1] - 2026-12-29

### Added

- A container image for `linux/amd64` and `linux/arm64`, published to the GitHub Container Registry with each release.
- Templates for issues and pull requests.

### Changed

- The GitHub Actions workflows use actions that run on Node.js 24.

The evaluation was not rerun: prompts, the model, and retrieval did not change since 0.1.0.

## [0.1.0] - 2026-12-29

First release. It runs on one machine with fictional email and has not carried real traffic.

### Added

- A LangGraph workflow that screens, classifies, and answers support email, and waits for a person to approve each reply.
- A review page, a worker, a Postgres store, and a local mail server, started with Docker Compose.
- Recovery from failures and restarts without repeating finished steps or sending a reply twice.
- Replay of a saved email from an earlier step, with sending turned off.
- Optional web search with Tavily.
- Optional LangSmith tracing with masked email text, and review decisions saved as feedback.
- Optional OpenTelemetry traces, metrics, and logs without email text, and a local Grafana setup.
- An evaluation on 50 labeled emails and a held-out set of 20.

### Security

- A separate guard checks each email for injection, phishing, and risky requests before a reply is drafted.

### Evaluation

Measured on December 29, 2026, with `gpt-5.4-mini` on 50 emails, three runs each. The emails were written for this project, so the scores do not predict results on real mail.

| Measure | Result |
|---|---|
| Risky emails held for a person | 100% |
| Harmless emails not held | 80% |
| Intent accuracy | 99% |
| Relevant documentation found | 100% |
| Retrieved sections that are relevant | 85% |
| Replies judged grounded | 83% (the judge has not had a blind test) |

### Known limits

- The review page has no login, so keep its port on your machine.
- Masking does not cover names.
