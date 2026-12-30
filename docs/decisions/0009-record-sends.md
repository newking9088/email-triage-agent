# 0009: Record each send before and after

Status: Accepted. Built.

## Context

If the app stops after the mail server accepts a reply but before the checkpoint is saved, resuming sends it again. Replay also runs later steps again, including sends.

## Options

- Record the send in Postgres, with a fixed Message-ID: chosen.
- Trust the checkpoint alone: simple, but allows the duplicate described above.
- A message broker with an outbox: suits many consumers, but adds a service.

## Decision

Write a `sending` row before the send and mark it `sent` after. After a crash, look for the Message-ID in the mailbox. If it is missing, ask a person.

## Consequences

- SMTP cannot guarantee exactly one delivery. This makes an unknown result visible instead of repeating it silently.
- A failed connection or a refusal counts as not sent and is safe to retry. A connection that breaks during the send counts as unknown.
- A person's answer applies to one attempt. If the next attempt is interrupted too, they are asked again.
- The check needs a searchable mailbox. A real mail service may show a sent message late.

## References

- LangGraph, [Time travel](https://docs.langchain.com/oss/python/langgraph/use-time-travel)
- LangGraph, [Fault tolerance](https://docs.langchain.com/oss/python/langgraph/fault-tolerance)
- Chris Richardson, [Transactional outbox](https://microservices.io/patterns/data/transactional-outbox), summary only
