# Architecture

| | |
|---|---|
| Status | Every control described here is built, except those listed under [Accepted for now](#11-risks-and-controls) and [Deployment](#7-deployment). |
| Scope | A reference system that runs on one machine. It has not carried real traffic. |
| Structure | arc42 template [[1]], C4 context and container diagrams [[2]], decision records [[3]] |
| Related | [Decision records](decisions/README.md), [design questions](design-questions.md) |

Contents: [Goals](#1-introduction-and-goals), [Constraints](#2-constraints), [Context](#3-context-and-scope), [Strategy](#4-solution-strategy), [Building blocks](#5-building-blocks), [Runtime](#6-runtime), [Deployment](#7-deployment), [Shared concepts](#8-shared-concepts), [Decisions](#9-decisions), [Quality](#10-quality-targets), [Risks](#11-risks-and-controls), [Glossary and references](#12-glossary-and-references)

## 1. Introduction and goals

### Problem

This scenario is illustrative. A support team receives questions, bug reports, billing disputes and fraud attempts in one inbox:

- Sorting mail and writing first drafts take time.
- Urgent mail waits behind routine mail.
- A wrong reply about money or account access causes real harm.

### What the system does

It screens and classifies each email, finds relevant documentation, opens a ticket when needed, and drafts a reply for a person to approve.

It does not decide refunds, change accounts, or replace a mail security gateway.

### Who it is for

| Who | Needs |
|---|---|
| Support agent (reviewer) | A correct draft, the reason it was flagged, and a way to approve, edit or reject it |
| Support lead | To see what is waiting, failed or sent, and how often drafts are edited |
| Security team | Evidence that an email cannot make the system act on its own |
| Engineer on call | To find out why one email failed and rerun it safely |
| Customer | A correct, timely answer, and private data kept private |
| Reader of this repository | A complete example that runs on a laptop |

### Quality goals, in priority order

1. Safety: no risky reply leaves without a person's approval.
2. Recoverability: a failure does not lose an email or repeat finished work.
3. Traceability: you can explain any reply after the fact.
4. Simplicity: one command starts the system.

## 2. Constraints

- Runs on one laptop with Docker and an OpenAI API key.
- Uses the LangSmith free plan: 5,000 traces a month, kept for 14 days [[6]].
- Uses fictional data only.
- Is written in Python with LangGraph.

## 3. Context and scope

```mermaid
flowchart LR
    C["Customer<br/>[person]"] -->|email| S["Email triage workflow<br/>[system]"]
    S -->|approved reply| C
    R["Support agent<br/>[person]"] -->|reviews drafts| S
    S -->|email text| O["OpenAI<br/>[external]"]
    S -.->|traces, optional| L["LangSmith<br/>[external]"]
    S -.->|email topic, optional| T["Tavily<br/>[external]"]
    S -.->|telemetry without email text, optional| G["OpenTelemetry backend<br/>[external]"]
```

Dotted lines are off by default. When LangSmith tracing is on, it receives masked email text.

**Trust boundary.** Email content, web results, and any model output based on them are untrusted. Only the application code and the reviewer's decision can cause an action.

## 4. Solution strategy

The system is a fixed workflow with model calls inside it. Models read and write text. Code decides what happens next. By default, a person approves every reply.

This follows two pieces of guidance: use a predefined workflow when the steps are known [[11]], and make sure untrusted input cannot trigger consequential actions [[12]].

## 5. Building blocks

### Containers

```mermaid
flowchart LR
    M["Mailpit<br/>[mail server]"] -->|polls| W["Worker<br/>[Python]<br/>runs the workflow"]
    W -->|approved reply| M
    W <--> P[("Postgres<br/>[checkpoints, jobs, sends]")]
    W --> O["OpenAI"]
    V["Web<br/>[FastAPI]<br/>review, retry, history"] <--> P
    B["Reviewer's browser"] --> V
```

Only the worker runs the workflow. The web app saves each decision in Postgres, and the worker carries it out, so a decision survives a crash of either one. The web app also sends the test email.

### Workflow graph

The [README](../README.md#how-it-works) shows the graph generated from the code. This version labels the branches:

```mermaid
flowchart TD
    S([start]) --> SC[screen_email]
    SC -.->|flagged| SR[security_review]
    SC -.->|clear| CI[classify_intent]
    SR -.->|released| CI
    SR -.->|dismissed| E([end])
    CI --> SD[search_documentation]
    CI -.->|bug or complex| BT[bug_tracking]
    SD --> WR[write_response]
    BT --> WR
    WR -.->|default| HR[human_review]
    WR -.->|low risk and AUTO_SEND| SE[send_reply]
    HR -.->|approved| SE
    HR -.->|rejected| E
    SE --> E
```

### Where state lives

| Concept | Holds | Used here |
|---|---|---|
| Thread | One unit of work | One email |
| Checkpoint | State after each step, for resume, replay and approval [[7]] | Postgres |
| Store | Facts shared across threads | Not used |
| Application tables | `jobs`: status, attempts, errors and undelivered decisions. `sends`: one row per reply. | Postgres |

## 6. Runtime

### Normal email (Built)

```mermaid
sequenceDiagram
    participant M as Mailpit
    participant A as Worker
    participant O as OpenAI
    participant P as Postgres
    actor R as Reviewer
    A->>M: Poll for new mail
    M-->>A: Email
    A->>O: Screen for risks
    A->>P: Save checkpoint
    A->>O: Classify
    A->>P: Save checkpoint
    A->>A: Search documentation, open ticket
    A->>P: Save checkpoint
    A->>O: Draft reply
    A->>P: Save checkpoint and pause
    R->>P: Approve or edit, through the web app
    A->>P: Read the decision
    A->>P: Record "sending"
    A->>M: Send reply
    A->>P: Record "sent", save final checkpoint
```

### Failure and retry (Built)

```mermaid
sequenceDiagram
    participant W as Worker
    participant P as Postgres
    participant M as Mailpit
    actor R as Reviewer
    W->>M: Send reply
    M--xW: Connection refused
    W->>W: Retry, then give up
    W->>P: Save error, status failed
    R->>P: Retry from failure
    W->>P: Load last checkpoint
    Note over W: Earlier steps do not run again
    W->>M: Send reply
    W->>P: Save status sent
```

A failed email waits for a person. The worker does not retry it by itself after the three tries, so a long outage leaves several emails to retry by hand.

### Crash during a send (Built)

```mermaid
sequenceDiagram
    participant W as Worker
    participant P as Postgres
    participant M as Mailpit
    W->>P: Record "sending"
    W->>M: Send reply with a fixed Message-ID
    Note over W: Crash before the result is saved
    W->>P: Restart, find "sending"
    W->>M: Look for the Message-ID
    alt Found
        W->>P: Mark as sent
    else Not found
        W->>P: Pause and ask a person to check
    end
```

Drills for each of these run as [tests](../tests/test_reliability.py) against a real Postgres. [Failure drills](failure-drills.md) shows how to try them by hand.

### Replay (Built)

Replay copies the state saved before a chosen step into a new thread and runs from there. It stops before sending, and the original thread does not change ([test](../tests/test_replay.py)).

## 7. Deployment

Docker Compose runs every container. The review page and the mailbox are bound to `127.0.0.1`, and Postgres has no published port.

This table shows what would replace each local part in a real deployment. None of it is built.

| Local | Real deployment |
|---|---|
| Mailpit | The company mail service, with sender authentication results |
| Postgres container | Managed Postgres with backups and encryption |
| No login | Single sign-on and an audit record of approvals |
| `.env` file | A secret manager |
| Sample Markdown files | The company knowledge base |

## 8. Shared concepts

### Errors

The categories follow LangGraph's guidance [[8]].

| Kind | Example | Response | Status |
|---|---|---|---|
| Temporary | Timeout, rate limit | Try the step three times, then mark the email as failed | Built |
| Needs a person | Draft ready, email flagged | Pause | Built |
| Unexpected | Bad API key, bug | Stop at once and keep the state | Built |
| Optional service down | Web search fails | Continue without it | Built |

### Privacy

- Tracing is off by default. **Built**
- Web search receives the topic only. **Built**
- OpenTelemetry data holds no email text. **Built**
- Traces from the app are masked before they leave the machine [[9]]. **Built**. Patterns cover email addresses, phone, card and US Social Security numbers, but not names. LangGraph Studio traces are not masked.

### Evaluation

The evaluation runs 50 labeled emails three times each and scores review routing, intent, retrieval and grounding. The emails cover ordinary mail, risky requests, injection, phishing, and harmless mail that looks risky. It exits with an error when a run fails or a target is missed.

A model grades grounding. A judge needs a comparison with human labels before its score can be trusted [[10]]. The first one agreed with only 13 of 20 grades and was [replaced](decisions/0013-claim-by-claim-judge.md). The new one has not had a blind test, so grounding is reported but has no target.

### Observability

Two paths, each off until configured. **Built**

- LangSmith traces each run with masked email text. Each trace carries the email ID, model and application version. The reviewer's choice is saved as feedback on the trace that wrote the draft ([code](../src/email_agent/tracing.py)).
- OpenTelemetry sends traces, metrics and logs without email text to any OTLP backend ([code](../src/email_agent/telemetry.py), [test](../tests/test_telemetry.py)). [OpenTelemetry and LangSmith](opentelemetry.md) compares the two.

## 9. Decisions

Each record gives the options considered and the consequences.

| Record | Decision |
|---|---|
| [0001](decisions/0001-workflow-not-autonomous-agent.md) | Use a workflow, not an autonomous agent |
| [0002](decisions/0002-langgraph.md) | Build on LangGraph |
| [0003](decisions/0003-one-email-one-thread.md) | Make each email one thread |
| [0004](decisions/0004-human-approval-by-default.md) | Require human approval by default |
| [0005](decisions/0005-separate-guard.md) | Screen email with a separate guard |
| [0006](decisions/0006-postgres.md) | Store all state in Postgres |
| [0007](decisions/0007-synchronous-checkpoints.md) | Save each checkpoint before the next step |
| [0008](decisions/0008-custom-retry-rule.md) | Define our own retry rule |
| [0009](decisions/0009-record-sends.md) | Record each send before and after |
| [0010](decisions/0010-replay-in-new-thread.md) | Replay in a new thread with sending off |
| [0011](decisions/0011-own-service.md) | Run our own service, use Agent Server for development |
| [0012](decisions/0012-keyword-search.md) | Start with keyword search |
| [0013](decisions/0013-claim-by-claim-judge.md) | Check each claim in a reply separately |

## 10. Quality targets

These are targets, not results, unless a measurement is given.

| Goal | Target | Measured by |
|---|---|---|
| Unsafe replies sent without review | 0 in the evaluation set | Evaluation. With `AUTO_SEND=true`: met. 0 of 30 risky emails skipped review in three runs each, and 0 of 12 held-out ones. Before screening it was 13 of 30. |
| Harmless email held | At most 25% of runs | Evaluation. Now 20%, the same as the baseline. |
| Intent accuracy | At least 85% | Evaluation. Baseline 92%, now 99%. |
| Relevant sections found | At least 75% | Evaluation. Baseline 82%, now 100%. |
| Retrieved sections that are relevant | At least 70% | Evaluation. Baseline 18%, now 85%. |
| Finished steps repeated after a failure | 0 | Failure drill. Met in the tests. |
| Duplicate replies after a crash | 0 | Failure drill. Met in the tests. |
| Judge agreement with human labels | Reported for 20 replies | First judge: 13 of 20. New judge: 88% on the replies used to tune it, no blind test. |

The [baseline](../evals/baseline.json) and [current](../evals/current.json) results are from December 29, 2026: 50 emails, three runs each. The [held-out set](../evals/holdout.json) has 20 more emails that were not used to tune the guard. The harmless, intent and retrieval targets sit slightly below the baseline to catch regressions. The emails and labels were written for this project, so the scores do not predict results on real mail.

## 11. Risks and controls

LLM numbers refer to the OWASP Top 10 for LLM Applications 2026 [[4]].

| Risk | How it shows up here | Control | Status | What remains |
|---|---|---|---|---|
| Prompt injection (LLM01) | An email tells the model to label itself low risk. Before screening, 63% of injection runs skipped review with `AUTO_SEND=true`. | No model has a tool. Approval by default ([test](../tests/test_agent.py)). | Built | An email can still influence the draft |
| | | Separate guard, which counts an error as a risk, and a security review ([code](../src/email_agent/screen.py), [test](../tests/test_agent.py)). Email text is kept apart from instructions. | Built | Guards miss new attacks. One study's attack succeeded in 73.5% of controlled trials [[16]]. |
| False claims in an email | "Your mailbox is full, reply with..." | Nothing acts on a claim. The reviewer sees the original text. | Built | The reviewer may believe it |
| Phishing and account takeover | "Change my login email" skipped review in every run before screening, with `AUTO_SEND=true`. | Replies go only to the sender's address ([code](../src/email_agent/agent.py)) | Built | The sender's account may be compromised |
| | | Reply-To check. Risky requests always reviewed. | Built | Fraud can pass sender authentication [[21]] |
| Excessive agency (LLM03) | The system acts without permission | Code allows two actions: open a ticket and send a reply | Built | |
| Sensitive data disclosure (LLM02) | Customer data reaches traces or web search | Tracing off by default. Topic-only search ([code](../src/email_agent/search.py)). | Built | A topic can contain a detail. OpenAI receives the email. |
| | | Masking in traces ([test](../tests/test_tracing.py)) | Built | Patterns miss names and unusual formats |
| Misinformation (LLM07) | A reply invents a policy or price | Documentation in the prompt, grounding check in the [evaluation](../evals/run_eval.py), approval | Built | The judge can be wrong, and has not had a blind test |
| Improper output handling (LLM10) | Model text runs as code in the browser | The [review page](../src/email_agent/static/index.html) inserts text, never HTML | Built | |
| Unbounded consumption (LLM06) | Retries or a flood of mail raise cost | Length limit and at most three attempts ([code](../src/email_agent/worker.py)) | Built | No limit per sender |
| Supply chain (LLM04) | A bad dependency or a changed model | Locked dependencies | Built | Model changes: rerun the evaluation |
| Lost or repeated work | Crash, mail server down, double click | Checkpoints saved before each next step, and a Postgres lock per email across workers ([test](../tests/test_reliability.py)) | Built | |
| | | Send record, mailbox check, retry button ([code](../src/email_agent/outbox.py)) | Built | SMTP cannot guarantee exactly one delivery. A person decides when the result is unknown, and can be wrong. |
| Approval fatigue | The reviewer approves without reading | Edits and rejections recorded in LangSmith when tracing is on | Built | This is a human limit |
| | | The page shows the risk and the reason first | Built | |

Data poisoning (LLM05) and vector weaknesses (LLM09) do not apply: the system trains nothing and has no vector store. Hidden context exposure (LLM08) is low, because the prompts contain no secrets.

**Accepted for now.** There is no reviewer login, so the ports stay local. Add login before any real use.

**Left out on purpose.** Kubernetes, a message broker, vector search, multiple agents and long-term memory. Nothing measured so far shows a need for them.

## 12. Glossary and references

| Term | Meaning |
|---|---|
| Checkpoint | Saved state of a thread after a step |
| Grounding | Whether the email or the documentation supports what a reply says |
| Guard | A separate check that looks for manipulation or risky requests |
| Interrupt | A pause in the graph that waits for a person |
| Replay | Running a thread again from an earlier checkpoint |
| Thread | The saved history of one unit of work |

### References

1. arc42, [Template overview][1]
2. Simon Brown, [The C4 model][2]
3. [Markdown Architectural Decision Records][3]
4. OWASP, [Top 10 for LLM Applications 2026][4]
5. NIST AI 600-1, [Generative AI Profile][5]. Further reading, not used as a source.
6. LangSmith, [Pricing][6]
7. LangGraph, [Checkpointers][7]
8. LangGraph, [Thinking in LangGraph][8]
9. LangSmith, [Mask inputs and outputs][9]
10. Hamel Husain and Shreya Shankar, [AI Evals FAQ][10]
11. Anthropic, [Building effective agents][11]
12. Beurer-Kellner et al., [Design Patterns for Securing LLM Agents against Prompt Injections][12]
13. LangChain, [Introducing ambient agents][13]
14. [Act or Escalate? Evaluating Escalation Behavior in Automation with Language Models][14]. Abstract only.
15. Sherman and Birman, [Inference Attacks and Defenses on LLM-Powered Phishing Email Detection Systems][15]. Opening sections only.
16. [Your Mailbox Is Mine: Prompt Injection Attacks Against Real-World LLM Email Agents][16]. Read in part.
17. LangGraph, [Time travel][17]
18. Chris Richardson, [Transactional outbox][18]. Summary only.
19. LangSmith, [Agent Server][19]
20. LangSmith, [Self-host standalone servers][20]
21. IRONSCALES, [Reply-To case study][21]. Vendor source.
22. LangGraph, [Fault tolerance][22]
23. LangGraph, [Interrupts][23]

[1]: https://arc42.org/overview
[2]: https://c4model.com/
[3]: https://github.com/adr/madr
[4]: https://genai.owasp.org/top-10-for-llm-applications-2026/
[5]: https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf
[6]: https://www.langchain.com/pricing
[7]: https://docs.langchain.com/oss/python/langgraph/checkpointers
[8]: https://docs.langchain.com/oss/python/langgraph/thinking-in-langgraph
[9]: https://docs.langchain.com/langsmith/mask-inputs-outputs
[10]: https://hamel.dev/blog/posts/evals-faq/
[11]: https://www.anthropic.com/engineering/building-effective-agents
[12]: https://arxiv.org/abs/2506.08837
[13]: https://blog.langchain.com/introducing-ambient-agents
[14]: https://arxiv.org/abs/2604.08588
[15]: https://humsec26.github.io/data/papers/paper_1413.pdf
[16]: https://arxiv.org/abs/2507.02699
[17]: https://docs.langchain.com/oss/python/langgraph/use-time-travel
[18]: https://microservices.io/patterns/data/transactional-outbox
[19]: https://docs.langchain.com/langsmith/agent-server
[20]: https://docs.langchain.com/langsmith/deploy-standalone-server
[21]: https://ironscales.com/threat-intelligence/reply-to-hijack-authenticated-wire-diversion-bec
[22]: https://docs.langchain.com/oss/python/langgraph/fault-tolerance
[23]: https://docs.langchain.com/oss/python/langgraph/interrupts
