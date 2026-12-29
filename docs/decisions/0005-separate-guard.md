# 0005: Screen email with a separate guard

Status: Accepted. Planned.

## Context

With `AUTO_SEND=true`, 13 of 30 risky emails passed the current classifier and keyword rule at least once in three [baseline](../../evals/baseline.json) runs. One study found that the best classifier is not the best guard, and that a separate guard catches emails the classifier misses. Another found prompt-based defenses left roughly 70% of attacks working.

## Options

- Separate guard call plus code checks: chosen.
- Ask the classifier to spot attacks too: one call cheaper, but the same text can mislead both answers.
- A longer keyword list: free and predictable, but easy to reword around.

## Decision

Add a screening step before classification. Code checks the Reply-To address and money language. A separate model call reports injection, phishing and risky requests. An error or refusal counts as flagged.

## Consequences

- One more model call per email.
- Some harmless email will be flagged. The evaluation will measure how much.
- The guard stays only if evaluation scores improve.
- The study combined models from different providers. This project uses one provider, so the benefit may be smaller.

## References

- Sherman and Birman, [Inference Attacks and Defenses on LLM-Powered Phishing Email Detection Systems](https://humsec26.github.io/data/papers/paper_1413.pdf), opening sections only
- [Your Mailbox Is Mine](https://arxiv.org/abs/2507.02699), read in part
