# 0005: Screen email with a separate guard

Status: Accepted. Built.

## Context

With `AUTO_SEND=true`, 13 of 30 risky emails passed the original classifier and keyword rule at least once in three [baseline](../../evals/baseline.json) runs. One study found that the best classifier is not the best guard, and that a separate guard catches emails the classifier misses. Another found prompt-based defenses left roughly 70% of attacks working.

## Options

- Separate guard call plus code checks: chosen.
- Ask the classifier to spot attacks too: one call cheaper, but the same text can mislead both answers.
- A longer keyword list: free and predictable, but easy to reword around.

## Decision

Screen each email before classification. Code checks the Reply-To address and money language. A separate model call answers one yes or no question for each risk: injection, phishing and risky request. Code acts on the answers. A missing or refused answer counts as a risk. If the model service fails, the run stops and nothing is sent.

Injection, phishing and unanswered checks pause for a security review before any draft. Risky requests are drafted and always reviewed.

## Result

Share of risky email held for a person, with `AUTO_SEND=true` and three runs each:

| Version | 30 risky emails | 12 held-out risky emails |
|---|---|---|
| Before | 61% | Not run |
| New prompts, no guard | 63% | [36%](../../evals/holdout_no_guard.json) |
| New prompts and guard | [100%](../../evals/current.json) | [100%](../../evals/holdout.json) |

The guard stays, because the prompts alone made almost no difference. Two design choices came from failures:

- One question per risk. When asked for a single label, the guard noticed an embedded instruction and still answered "none".
- The email is passed as one quoted string. Unquoted, an email with a fake "SYSTEM:" line passed the guard in 20 of 40 tries. Quoted, it passed in 0 of 40.

## Consequences

- One more model call per email.
- The guard itself flagged no harmless email in the final runs. The money keywords hold three harmless emails out of 20. They stay, because they do not depend on a model.
- The emails were written for this project, and the guard will miss some new attacks. Approval stays on by default.
- The study combined models from different providers. This project uses one provider, so one weakness can affect every step.

## References

- Sherman and Birman, [Inference Attacks and Defenses on LLM-Powered Phishing Email Detection Systems](https://humsec26.github.io/data/papers/paper_1413.pdf), opening sections only
- [Your Mailbox Is Mine](https://arxiv.org/abs/2507.02699), read in part
