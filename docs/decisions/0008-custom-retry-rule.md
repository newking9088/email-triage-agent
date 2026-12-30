# 0008: Define our own retry rule

Status: Accepted. Built.

## Context

We checked LangGraph 1.2.6. Its default retry rule skips `OSError`, and Python's SMTP errors are a kind of `OSError`, so failed sends would not be retried. It does retry an OpenAI authentication error, which cannot succeed.

## Options

- Our own rule: chosen.
- The default rule: no code, but wrong for both cases above.
- Retry everything: hides real bugs and adds cost.

## Decision

Retry timeouts, dropped connections, rate limits and server errors. Try three times, then stop. Stop at once on anything else. Both keep the state. Turn off the OpenAI client's own retries, so the two do not multiply.

## Consequences

- The rule has a [test](../../tests/test_reliability.py) for each kind of error.
- A failed email waits for a person to press **Retry from failure**.
- The guard follows the same rule. If the model service fails, the run stops. If the answer is missing or refused, the email is flagged.
- LangGraph timeouts work only on async steps, so timeouts are set on the OpenAI and SMTP clients.

## References

- LangGraph, [Fault tolerance](https://docs.langchain.com/oss/python/langgraph/fault-tolerance)
