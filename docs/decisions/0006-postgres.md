# 0006: Store all state in Postgres

Status: Accepted. Built for checkpoints, planned for status and sends.

## Context

Paused email must survive a restart, and more than one worker should be able to run.

## Options

- Postgres: chosen. It holds checkpoints, application tables and locks in one place.
- SQLite: no server to run, but not suited to several workers. It is still in the code for the command line and tests, and its removal is planned.
- Postgres plus Redis: useful at higher volume, but a second service this project does not need yet.

## Decision

Use one Postgres database for all state.

## Consequences

- Readers need Docker.
- Saved email text stays until deleted. There is no retention rule yet.

## References

- LangGraph, [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
