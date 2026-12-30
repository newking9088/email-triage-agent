# 0006: Store all state in Postgres

Status: Accepted. Built.

## Context

Paused email must survive a restart, and more than one worker should be able to run.

## Options

- Postgres: chosen. It holds checkpoints, application tables and locks in one place.
- SQLite: no server to run, but not suited to several workers. It was used at first and has been removed, so the storage that is tested is the storage that runs.
- Postgres plus Redis: useful at higher volume, but a second service this project does not need yet.

## Decision

Use one Postgres database for all state.

## Consequences

- Readers need Docker.
- Advisory locks keep two workers off the same email. Postgres frees a lock when its connection ends, so a dead worker does not block an email.
- The web app and the workers share a queue in the `jobs` table, so no message broker is needed.
- Saved email text stays until deleted. There is no retention rule yet.

## References

- LangGraph, [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
