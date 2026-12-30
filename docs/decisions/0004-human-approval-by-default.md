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
- Reviewers may start approving without reading. Edits and rejections are recorded in LangSmith when tracing is on.
- With `AUTO_SEND=true`, 13 of 30 risky emails skipped review at least once in the [baseline](../../evals/baseline.json). [Screening](0005-separate-guard.md) brought that to 0, but new attacks can still pass.

## References

- LangChain, [Introducing ambient agents](https://blog.langchain.com/introducing-ambient-agents)
- [Act or Escalate?](https://arxiv.org/abs/2604.08588), abstract only
