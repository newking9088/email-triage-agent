# 0002: Build on LangGraph

Status: Accepted. Built.

## Context

Work must pause for a person, possibly for days, and resume after a restart.

## Options

- LangGraph: chosen. Saved state and pauses are built in.
- Plain code with a job queue: fewer concepts, but we would write our own pause and resume.
- A general workflow engine such as Temporal: strong recovery, but another service to run and learn.

## Decision

Use a LangGraph graph with a checkpointer and `interrupt()`.

## Consequences

- A step that contains `interrupt()` runs again from its start on resume, so it must have no side effects before the pause.
- Upgrades need care. Some behavior in these records was checked in version 1.2.6.

## References

- LangGraph, [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
- LangGraph, [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
