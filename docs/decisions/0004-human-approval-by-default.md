# 0004: Require human approval by default

Status: Accepted. Built.

## Context

A wrong reply about money or account access costs more than a slow one.

## Options

- A person approves every reply: chosen as the default.
- Send automatically above a confidence score: faster, but research found models' escalation thresholds vary widely and their self-estimates are miscalibrated.
- Send automatically by rule: available through `AUTO_SEND=true`, and off by default.

## Decision

Every reply pauses unless `AUTO_SEND` is exactly `true`. Rules in code decide what may skip review. Model confidence is not used.

## Consequences

- Every reply needs a person's time.
- Reviewers may start approving without reading. Tracking the edit rate is planned.
- In the last evaluation run with `AUTO_SEND=true`, two risky emails were not held.

## References

- LangChain, [Introducing ambient agents](https://blog.langchain.com/introducing-ambient-agents)
- [Act or Escalate?](https://arxiv.org/abs/2604.08588), abstract only
