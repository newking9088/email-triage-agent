# Architecture

A production-style reference that runs on one machine. It has not carried real traffic.

## Components

```mermaid
flowchart LR
    C[Customer] -->|SMTP| M[Mailpit]
    M -->|poll| A[App: poller, agent, review API]
    A <--> P[(Postgres checkpoints)]
    A -->|model calls| O[OpenAI]
    R[Reviewer] -->|browser| A
    A -->|approved reply| M
```

The graph itself is described in the [README](../README.md#how-it-works).

## Decisions

**LangGraph for the workflow.** The process has a fixed shape with one pause that may last hours. A graph with a checkpointer saves state at each step and resumes from it. A free-form tool-calling agent would add choices this task does not need.

**Human review by default.** A wrong reply about money or account access costs more than a delayed one. Automatic sending is opt-in.

**Rules in code on top of the model.** The email is untrusted input and can steer the model's classification, so routing also checks the text directly. Evaluation shows that rewording gets past this check, so it is a second line of defence, not a guarantee.

**Checkpointer as the only store.** One source of truth, with nothing to keep in step. The cost is that listing emails reads every checkpoint, which needs a separate table as volume grows.

**Polling inside the web process.** One process makes per-email locking simple. It also means exactly one replica.

**Web search is opt-in.** It only runs with a Tavily key, receives the topic rather than the email, and forces human review because web pages can carry instructions.

**Keyword search.** No extra service or cost, and easy to inspect. It also returns loosely related sections, so retrieval needs its own evaluation before it is improved.

## Failure behaviour

| Failure | What happens now |
|---|---|
| Model or mail server call fails | The run resumes from its last saved step, up to three attempts per process, then shows as failed |
| Web search fails | The draft uses the local knowledge base only |
| App restarts | Paused and unfinished emails are picked up from Postgres |
| Approve is clicked twice | A per-email lock and the saved state allow one reply |
| App stops after the mail server accepts a reply but before the step is saved | **The reply can be sent twice** |
| A second app replica is started | **Locks are not shared, so duplicates are possible** |

## Not built yet

- Login for reviewers and an audit record. All ports are bound to the local machine for this reason.
- Idempotent sending and a lock shared through the database.
- Separate worker process, metrics and model cost tracking.
- A check for account changes and instructions aimed at the assistant.
