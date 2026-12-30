# Glossary

## The workflow

| Term | Meaning |
|---|---|
| Workflow | Fixed steps in code, with model calls inside them. The code decides what happens next. |
| Node | One step of the workflow, such as `classify_intent` |
| Thread | The saved history of one unit of work. Here, one email. |
| Checkpoint | Saved state of a thread after a step |
| Interrupt | A pause in the workflow that waits for a person |
| Guard | A separate check that looks for manipulation or risky requests |
| Security review | The pause for an email that the guard flagged |
| Replay | Running a thread again from an earlier checkpoint, with sending turned off |

## Risks

| Term | Meaning |
|---|---|
| Prompt injection | Text in an email that tries to give the model instructions |
| Phishing | An email that tries to trick someone into giving up access, money, or data |
| Risky request | A request where a wrong reply could cause harm, such as a change to account access |
| Masking | Replacing details such as addresses and card numbers before a trace leaves your machine |

## Evaluation

| Term | Meaning |
|---|---|
| Grounding | Whether the email or the documentation supports what a reply says |
| Judge | A model that grades replies. It needs comparison with human grades before you trust it. |
| Held-out set | Emails that were not used to tune the system, kept to check that results hold |
| Baseline | Saved results that later runs are compared with |

## Tracing and telemetry

| Term | Meaning |
|---|---|
| Trace | The record of one run of the workflow |
| Span | One timed operation inside an OpenTelemetry trace |
| Run | LangSmith's record of one operation, with its input and output |
| OpenTelemetry | A standard for traces, metrics, and logs |
| OTLP | The protocol that sends OpenTelemetry data to a backend |

See [OpenTelemetry and LangSmith](opentelemetry.md) for what each one receives.
