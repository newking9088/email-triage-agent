# 0007: Save each checkpoint before the next step

Status: Accepted. Planned.

## Context

LangGraph can save a checkpoint before the next step (`sync`), during it (`async`) or only at the end (`exit`). The default in version 1.2.6 is `async`, which can lose the latest checkpoint in a crash.

## Options

- `sync`: chosen.
- `async`: slightly faster, with a small risk of repeating a step.
- `exit`: fastest, but a crash loses the whole run.

## Decision

Run the graph with `durability="sync"`.

## Consequences

- Each step waits for a database write. We expect this to be small next to a model call, but have not measured it.

## References

- LangGraph, [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
