# 0003: Make each email one thread

Status: Accepted. Built.

## Context

A thread is the unit LangGraph saves, resumes and replays.

## Options

- One thread per email: chosen. It has a clear start and end.
- One thread per customer: keeps context, but state grows and one failure blocks later mail.
- One thread per conversation: closer to how people write, but messages can arrive while a draft waits for review.

## Decision

Use the mail server's message ID as the thread ID.

## Consequences

- Processing the same email twice is easy to detect.
- The workflow does not see earlier messages in a conversation. Linking them through metadata is not built.

## References

- LangGraph, [Checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers)
