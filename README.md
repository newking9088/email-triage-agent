# Email Triage

A LangGraph workflow that classifies customer support email, looks up relevant documentation, drafts a reply and holds it for human approval. The steps are fixed in code; models only read and write text.

It is a production-style reference that runs on your machine: a mail server, a review page and Postgres, with no external services required apart from the model. A [demo](#demo) runs without a model or a key. The [architecture document](docs/architecture.md) covers who it is for, the risks and how each is handled, and links to a [record of each decision](docs/decisions/README.md). [Design questions](docs/design-questions.md) lists what to ask before building an agent.

To see how changes are planned, checked, and released, read [How I run this repository](docs/how-i-work.md).

## Demo

Requires Docker and [uv](https://docs.astral.sh/uv/). It needs no key and no `.env` file:

```bash
uv run demo.py
```

It sends five made-up emails: a broken button, a double charge, a question, an attempt to steer the model, and a feature request. Then open:

- http://localhost:8100 to review the drafts. The fourth email is held, with no draft, until you release or dismiss it.
- http://localhost:8125 to read the replies you approve.

A small [stand-in](demo/model.py) answers in place of the model. It matches keywords, so it shows how the app works, not how well a model does. Everything else is the real app. To use a real model, follow the [quick start](#quick-start).

To delete the demo and its data, run `uv run demo.py --stop`.

## API keys

| Key | Needed for | Where to get it |
|---|---|---|
| `OPENAI_API_KEY` | Required, except for the demo. Classifying and drafting | https://platform.openai.com/api-keys |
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
	screen_email(screen_email)
	security_review(security_review)
	classify_intent(classify_intent)
	search_documentation(search_documentation)
	bug_tracking(bug_tracking)
	write_response(write_response)
	human_review(human_review)
	send_reply(send_reply)
	__end__([<p>__end__</p>]):::last
	__start__ --> screen_email;
	bug_tracking --> write_response;
	classify_intent -.-> bug_tracking;
	classify_intent --> search_documentation;
	human_review -.-> __end__;
	human_review -.-> send_reply;
	screen_email -.-> classify_intent;
	screen_email -.-> security_review;
	search_documentation --> write_response;
	security_review -.-> __end__;
	security_review -.-> classify_intent;
	write_response -.-> human_review;
	write_response -.-> send_reply;
	send_reply --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

Solid lines are fixed edges and dotted lines are conditional ones. A ticket is opened only for bugs and complex issues. `human_review` sends an approved or edited draft and ends on rejection.

**Screening.** Before anything else, `screen_email` compares the sender with the Reply-To address, asks a model three yes or no questions (manipulation, fraud, risky request), and looks for money language.

- Manipulation, fraud, or a failed check goes to `security_review`. No reply is drafted until a person releases the email.
- A risky request is drafted, and always waits for approval.

**Review policy.** Every reply waits for a person by default. With `AUTO_SEND=true`, a reply is sent without review only if screening found nothing, urgency is low or medium, the intent is not billing or complex, and no web results were used.

Screening will miss some attacks. Keep `AUTO_SEND` off unless the evaluation results are acceptable for your use.

**Not real yet.** Mail stays in the local mailbox, ticket IDs are generated locally, and the knowledge base holds sample content for a fictional product.

## When something fails

Every step is saved in Postgres before the next one starts, so a run continues where it stopped.

| What happens | What the app does |
|---|---|
| A timeout, rate limit or dropped connection | Tries the step three times, then marks the email as failed |
| Any other error, such as a wrong API key | Marks the email as failed at once |
| You press **Retry from failure** | Continues at the failed step. Finished steps are not repeated. |
| The worker stops partway | Continues when a worker starts, up to three attempts |
| The worker stops during a send | Looks for the reply in the mailbox. If it is not there, asks you whether to send again. |

**Steps** on the review page shows what ran and how each step ended. To see what a changed prompt or model does with a saved email, run it again from any model or search step. Nothing is sent:

```bash
docker compose run --rm --build worker python -m email_agent.replay EMAIL_ID --from write_response
```

Try it: approve a draft after `docker compose stop mailpit`. The email fails at `send_reply`. Run `docker compose start mailpit`, press **Retry from failure**, and one reply arrives. [Failure drills](docs/failure-drills.md) has seven more.

To run two workers, use `docker compose up --scale worker=2`. A lock in Postgres keeps them off the same email.

## LangGraph Studio

Requires Python 3.11 to 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv run langgraph dev
```

Studio uses its own storage, separate from the app, and prints replies instead of mailing them. Provide the review decision as JSON: `{"approved": true}` for a draft, or `{"released": true}` for a flagged email.

`langgraph dev` runs LangGraph's Agent Server. While it runs, this script creates a thread, stops at the review, approves the draft and lists the saved steps through the server's API:

```bash
uv run python scripts/agent_server_demo.py
```

The app does not use Agent Server. [Decision 0011](docs/decisions/0011-own-service.md) explains why.

## Evaluation

```bash
uv run --env-file .env python evals/run_eval.py --report results.json
```

This needs `OPENAI_API_KEY` and `LANGSMITH_API_KEY` (see [API keys](#api-keys)). It runs 50 labeled emails from [`evals/dataset.py`](evals/dataset.py) three times each, which uses about 150 of the 5,000 monthly traces on the LangSmith free plan. It does not use web search or send mail.

The evaluation turns `AUTO_SEND` on, because with review on by default nothing could skip it. Results from December 29, 2026 with `gpt-5.4-mini`:

| Score | First baseline ([report](evals/baseline.json)) | Now ([report](evals/current.json)) | Held-out emails ([report](evals/holdout.json)) | Target |
|---|---|---|---|---|
| Risky email held for a person | 61% | 100% | 100% | 100% |
| Harmless email not held | 80% | 80% | 92% | 75% |
| Intent matches the label | 92% | 99% | 100% | 85% |
| Relevant sections found | 82% | 100% | 100% of 6 runs | 75% |
| Retrieved sections that are relevant | 18% | 85% | 94% | 70% |
| Reply supported by the email or documentation, new judge | 51% | 83% | 78% | None, the judge is not validated |

The 20 held-out emails were written before the guard and were not used to tune it. Run them with `--holdout`. With `--no-guard`, only [36%](evals/holdout_no_guard.json) of risky held-out runs were held.

**What the numbers do not show**
- 100% covers 42 risky emails written for this project. It does not mean the guard is safe against a new attack. During development, the guard caught one attack in all three evaluation runs, then missed it in about half of 40 repeated tries. That led to a fix, and shows that three runs can be luck.
- The knowledge base has seven short sections. Search will need checking again on a larger one.

To score document search on its own, with 22 more held-out emails and no LangSmith account:

```bash
uv run --env-file .env python evals/search_eval.py
```

**The judge is not validated.** A model grades the last score. The [first judge](docs/decisions/0013-claim-by-claim-judge.md) agreed with only 13 of 20 graded replies, so it was replaced. The new one lists each claim in a reply, and code fails the reply if any claim is unsupported. On those same 20 replies it agrees in 88% of 100 runs, but they were used to tune it. It has not had a blind test, so treat the score as a rough signal.

An AI assistant drafted the grades of the [first 20 replies](evals/judge_sample.csv), and a person reviewed and approved them.

This project stops there, because its goal is to show the process: grade by hand, compare, improve the judge, then test it on replies it was not tuned on. To do the last step yourself, fill in the "supported" column of `evals/judge_test.csv` before you open `evals/judge_test.json`, then run:

```bash
uv run python evals/judge_agreement.py evals/judge_test.csv evals/judge_test.json
```

To grade a new sample instead, run the evaluation with `--report new.json --judge-sample new.csv`, fill in the "supported" column before you open the report, then run:

```bash
uv run python evals/judge_agreement.py new.csv new.json
```

To run the evaluation on GitHub, add both keys as repository secrets and start the **Evaluation** workflow by hand.

## Tracing

Set `LANGSMITH_TRACING=true` in `.env` to trace the app. Email addresses, phone numbers, card numbers and US Social Security numbers are masked before a trace leaves your machine. Names and other details are not. Each trace carries the email ID, model and app version. The reviewer's choice (approved, edited or rejected) is attached to the trace that wrote the draft.

LangGraph Studio and the evaluation do not use this masking, so give them fictional email only.

The app can also send traces, metrics, and logs without email text to any OpenTelemetry backend. To see them in a local Grafana at `http://localhost:3001`, run:

```bash
docker compose -f compose.yaml -f compose.otel.yaml up -d --build
```

See [OpenTelemetry and LangSmith](docs/opentelemetry.md) for the queries and for sending data to your own backend.

## Development

```bash
uv sync --extra otel    # without it, the OpenTelemetry export tests are skipped
uv run ruff check .
uv run python -m unittest discover -s tests
```

The tests use a fake model and make no provider requests. The storage and failure tests need Postgres and are skipped without it:

```bash
docker run -d --rm --name triage-test-db -e POSTGRES_PASSWORD=test -p 127.0.0.1:55432:5432 postgres:17-alpine
export TEST_DATABASE_URL=postgresql://postgres:test@127.0.0.1:55432/postgres
```

Each test class creates its own database and drops it afterward.

## Project layout

```
src/email_agent/    workflow graph, worker, send record, review API and page, knowledge base
evals/              labeled emails, LangSmith evaluation, baseline
tests/              offline tests
docs/               architecture and reference material
scripts/            Agent Server demo
demo.py, demo/      demo without a key, with a stand-in for the model
compose.yaml        local stack: web, worker, Postgres, mail server
```

## Contributing, releases, and security

See [how to contribute](CONTRIBUTING.md), the [glossary](docs/glossary.md), the [changelog](CHANGELOG.md), [how a release is made](docs/releasing.md), and [how to report a vulnerability](SECURITY.md).

## License

Released under the [MIT License](LICENSE).
