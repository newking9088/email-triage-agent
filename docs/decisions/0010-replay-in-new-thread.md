# 0010: Replay in a new thread with sending off

Status: Accepted. Built.

## Context

Engineers need to rerun a real failure with a changed prompt. Replaying from a checkpoint runs every later step again, and model output may differ.

## Options

- Copy the state to a new thread and disable sending: chosen.
- Replay in the original thread: built in, but it mixes test runs with the customer's record.
- Rebuild the input by hand: safe, but slow and easy to get wrong.

## Decision

A [command](../../src/email_agent/replay.py) copies the state saved before a chosen step into a new thread and runs from there without sending.

## Consequences

- The original record does not change.
- The run stops before `send_reply`, even when `AUTO_SEND` would have skipped review.
- Replays stay in Postgres until deleted. They do not appear on the review page.
- Replay shows what the workflow does now, not exactly what it did then.

## References

- LangGraph, [Time travel](https://docs.langchain.com/oss/python/langgraph/use-time-travel)
