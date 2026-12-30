# 0013: Check each claim in a reply separately

Status: Accepted. Built, not validated.

## Context

The evaluation uses a model to judge whether a reply is supported by the email and the documentation. The first judge gave one verdict per reply. It agreed with 13 of 20 [grades](../../evals/judge_sample.csv) that an AI assistant drafted and a person approved. It let invented details through, and failed one reply for being off topic.

## Options

- List and label each claim, with a stronger model: chosen.
- List and label each claim, with the model that writes the replies: cheaper, but misses more.
- One verdict per reply: simple, but one good sentence can excuse a bad one.

## Decision

The judge labels each claim by kind (company fact, action done, promise, other) and by source (email, documentation, nothing). Code fails the reply if any claim other than "other" has no source.

## Result

Each judge graded the same 20 replies five times:

| Judge | Agreement | Unsupported replies missed |
|---|---|---|
| One verdict, `gpt-5.4-mini` | 64% | 19 of 45 |
| Per claim, `gpt-5.4-mini` | 80% | 11 of 45 |
| Per claim, `gpt-5.4`, before the last wording changes | 87% | 3 of 45 |
| Per claim, `gpt-5.4`, now | 88% | 1 of 45 |

These replies were used to tune the judge, so 88% is an optimistic number.

## Consequences

- Scores from the two judges cannot be compared. The first baseline scored 75% with the old judge and 51% with the new one.
- The result depends on the wording of the prompt. One sentence about channels and processes moved the current score from 97% to 83%.
- The judge leans strict: on the 20 replies, 11 of its 12 errors were supported replies that it failed.
- Before relying on this score, run a blind test. [20 other replies](../../evals/judge_test.csv) are ready to grade. This project leaves that step to the reader. Up to half of them were chosen because one of the judges failed them.

## References

- Hamel Husain and Shreya Shankar, [AI Evals FAQ](https://hamel.dev/blog/posts/evals-faq/)
- LangSmith, [Evaluation concepts](https://docs.langchain.com/langsmith/evaluation-concepts)
