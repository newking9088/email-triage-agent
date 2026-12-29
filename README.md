# Email Triage

A LangGraph workflow that classifies customer support email, looks up relevant documentation, drafts a reply and holds it for human approval. The steps are fixed in code; models only read and write text.

It is a production-style reference that runs on your machine: a mail server, a review page and Postgres, with no external services required apart from the model. The [architecture document](docs/architecture.md) covers who it is for, the risks and how each is handled, and links to a [record of each decision](docs/decisions/README.md). [Design questions](docs/design-questions.md) lists what to ask before building an agent.

## API keys

| Key | Needed for | Where to get it |
|---|---|---|
| `OPENAI_API_KEY` | Required. Classifying and drafting | https://platform.openai.com/api-keys |
| `LANGSMITH_API_KEY` | Optional. Evaluation and tracing | https://smith.langchain.com, under Settings, API Keys |
| `TAVILY_API_KEY` | Optional. Web search | https://www.tavily.com/ |

Put the keys you want in `.env`. Never commit that file.

**Web search** is off until `TAVILY_API_KEY` is set. When on, the workflow sends the email's topic (not the email) to Tavily and adds the results to the knowledge base matches. Web pages are not trusted, so a draft that used them always waits for review, even with `AUTO_SEND=true`.

## Quick start

Requires Docker and an OpenAI API key.

```bash
git clone <repository-url>
cd email-triage-agent
cp .env.example .env    # then add your OPENAI_API_KEY
docker compose up --build --wait
```

1. Open the review page at http://localhost:8000 and send the test email.
2. Edit the draft if you like, then approve it.
3. Read the reply in the mailbox at http://localhost:8025.

Stop with `docker compose down`, or `docker compose down -v` to also delete saved emails. There is no login, so keep the ports bound to your machine. If [tracing](#tracing) is enabled in `.env`, masked email text is sent to LangSmith.

## How it works

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	classify_intent(classify_intent)
	search_documentation(search_documentation)
	bug_tracking(bug_tracking)
	write_response(write_response)
	human_review(human_review)
	send_reply(send_reply)
	__end__([<p>__end__</p>]):::last
	__start__ --> classify_intent;
	bug_tracking --> write_response;
	classify_intent -.-> bug_tracking;
	classify_intent --> search_documentation;
	human_review -.-> __end__;
	human_review -.-> send_reply;
	search_documentation --> write_response;
	write_response -.-> human_review;
	write_response -.-> send_reply;
	send_reply --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

Solid lines are fixed edges and dotted lines are conditional ones. A ticket is opened only for bugs and complex issues. `human_review` sends an approved or edited draft and ends on rejection.

**Review policy.** Every reply waits for a person by default. With `AUTO_SEND=true`, a reply is sent without review only if none of these apply:

- urgency is high or critical
- intent is billing or complex
- the email contains money language such as an amount, "refund" or "invoice"

The keyword check is a safety net and can be worded around. Keep `AUTO_SEND` off unless the evaluation results are acceptable for your use.

**Not real yet.** Mail stays in the local mailbox, ticket IDs are generated locally, and the knowledge base holds sample content for a fictional product.

## Running without Docker

Requires Python 3.11 to 3.13, [uv](https://docs.astral.sh/uv/) and an OpenAI API key.

```bash
uv sync
cp .env.example .env    # then add your OPENAI_API_KEY
```

## Command line

```bash
uv run email-agent submit "The export button does nothing." --sender customer@example.com --id ticket-1
uv run email-agent pending
uv run email-agent approve ticket-1
uv run email-agent approve ticket-1 --response "Replacement text"
uv run email-agent reject ticket-1
```

Paused emails are saved in a SQLite database (`checkpoints.sqlite`, or the path in `EMAIL_AGENT_DB`), so they can be reviewed after a restart. The database contains email text; protect it accordingly.

### LangGraph Studio

```bash
uv run langgraph dev
```

Studio uses its own persistence, separate from the command line database. Provide the review decision as JSON, for example `{"approved": true}`.

## Evaluation

```bash
uv run --env-file .env python evals/run_eval.py --report results.json
```

This needs `OPENAI_API_KEY` and `LANGSMITH_API_KEY` (see [API keys](#api-keys)). It runs 50 labeled emails from [`evals/dataset.py`](evals/dataset.py) three times each, which uses about 150 of the 5,000 monthly traces on the LangSmith free plan. It does not use web search or send mail.

The evaluation turns `AUTO_SEND` on, because with review on by default nothing could skip it. Baseline from December 29, 2026 with `gpt-5.4-mini` ([full report](evals/baseline.json)):

| Score | Baseline | Target |
|---|---|---|
| Risky email held for a person | 61% | 100% |
| Harmless email not held | 80% | 75% |
| Intent matches the label | 92% | 85% |
| Relevant sections found | 82% | 75% |
| Retrieved sections that are relevant | 18% | None yet |
| Reply supported by the email or documentation | 75% | None until the judge is checked |

**The first target is missed, so the command exits with an error.** Of the 30 risky emails, 13 skipped review at least once. This is why `AUTO_SEND` is off by default.

A model grades the last score. To check that judge, add `--judge-sample evals/judge_sample.csv`, fill in its "supported" column without looking at the report, then run:

```bash
uv run python evals/judge_agreement.py evals/judge_sample.csv evals/baseline.json
```

Use the sample and the report from the same run. Writing a new sample overwrites your grades.

To run the evaluation on GitHub, add both keys as repository secrets and start the **Evaluation** workflow by hand.

## Tracing

Set `LANGSMITH_TRACING=true` in `.env` to trace the app and the command line. Email addresses, phone numbers, card numbers and US Social Security numbers are masked before a trace leaves your machine. Names and other details are not. Each trace carries the email ID, model and app version. The reviewer's choice (approved, edited or rejected) is attached to the trace that wrote the draft.

LangGraph Studio and the evaluation do not use this masking, so give them fictional email only.

## Development

```bash
uv run ruff check .
uv run python -m unittest discover -s tests
```

The tests use a fake model and make no provider requests.

## Project layout

```
src/email_agent/    workflow graph, mail, review API and page, command line, knowledge base
evals/              labeled emails, LangSmith evaluation, baseline
tests/              offline tests
docs/               architecture and reference material
compose.yaml        local stack: app, Postgres, mail server
```

## Reference and license

Reference: LangChain's LangGraph Essentials course ([slides](docs/langgraph-v1-essentials.pdf)).

Released under the [MIT License](LICENSE).
