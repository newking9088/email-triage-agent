# OpenTelemetry and LangSmith

The app can send traces, metrics, and logs to any backend that accepts OpenTelemetry. It is off until you set an endpoint, and it never sends email text. LangSmith tracing is a separate switch, and you can use either one, both, or neither.

| Question | Look in |
|---|---|
| Is the service up, slow, or failing? How many emails were flagged, approved, or rejected? | OpenTelemetry |
| What did the model read and answer for this email? Why was it held? | LangSmith |

## How OTLP works

OpenTelemetry is a standard way for a program to describe what it does. It has three kinds of data, called signals:

| Signal | Answers | Example here |
|---|---|---|
| Trace | Where did the time go in one run? | A workflow span with one span for each step |
| Metric | How much and how often, over many runs? | Emails screened, by risk |
| Log | What happened at this moment? | `Email <id> run ended: paused` |

A span is one timed operation. Spans that share a trace ID form a trace.

OTLP (OpenTelemetry Protocol) is how that data leaves the app:

```mermaid
flowchart LR
    App["web and worker: OpenTelemetry SDK"] -- "OTLP over HTTP" --> Receiver["Collector or backend"]
    Receiver --> Store["Storage and dashboards"]
```

1. The SDK records spans, measurements, and log lines in memory.
2. A background thread groups them into batches. Metrics go out every 60 seconds by default.
3. It sends each batch as an HTTP `POST` in protobuf format to `/v1/traces`, `/v1/metrics`, or `/v1/logs` under your endpoint.
4. The receiver is a backend that accepts OTLP, or an [OpenTelemetry Collector](https://opentelemetry.io/docs/collector/) that filters the data and forwards it.

If the receiver is unreachable, the SDK logs warnings and drops the data after its retries. Email processing continues.

This app sends OTLP over HTTP only (port `4318` by convention), not gRPC (port `4317`).

## Run it locally

You need Docker and the [quick start](../README.md#quick-start) setup. No change to `.env` is needed.

1. Start the app with a local Grafana:

   ```bash
   docker compose -f compose.yaml -f compose.otel.yaml up -d --build
   ```

2. Open `http://localhost:8000`, send the test email, and approve the draft.
3. Wait about 15 seconds, then open `http://localhost:3001`. Select **Explore**.
4. Pick a data source at the top, and run its query:

| To see | Data source | Query |
|---|---|---|
| Logs | Loki | `{service_name="email-triage"}` |
| Traces | Tempo (query type **TraceQL**) | `{resource.service.name="email-triage"}` |
| Emails screened, by risk | Prometheus | `sum by (app_email_risk) (app_email_screened_total)` |
| Review decisions | Prometheus | `sum by (app_review_decision) (app_review_decisions_total)` |
| Input tokens | Prometheus | `sum(gen_ai_client_inference_usage_input_tokens_total)` |
| Run time in seconds, 95th percentile | Prometheus | `histogram_quantile(0.95, sum by (le) (rate(app_workflow_duration_seconds_bucket[5m])))` |

To go from a log line to its trace, select the line and then the **Trace** button under **Links**. A new trace can take a minute to appear in a Tempo search.

![Grafana log view listing runs that paused and ended, a dismissed security hold, and an approved draft](screenshots/grafana-logs.png)

To stop Grafana and turn export off:

```bash
docker compose up -d --remove-orphans
```

Grafana keeps its data only while its container exists.

## Send it to your own backend

Add your endpoint to `.env`:

```bash
OTEL_EXPORTER_OTLP_ENDPOINT=http://your-collector:4318
# If your backend needs a key, as comma-separated name=value pairs
OTEL_EXPORTER_OTLP_HEADERS=
# Optional, the default is email-triage
OTEL_SERVICE_NAME=email-triage
```

Then restart with `docker compose up -d --build`. The image already contains the OpenTelemetry packages. Outside Docker, install them with `uv sync --extra otel`.

These are [standard OpenTelemetry variables](https://opentelemetry.io/docs/specs/otel/protocol/exporter/), read by the SDK. You can also set one endpoint for each signal (`OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`, `..._METRICS_ENDPOINT`, `..._LOGS_ENDPOINT`). A per-signal endpoint is used as written, so include the `/v1/...` path, and set all three. `OTEL_SDK_DISABLED=true` turns export off.

`OTEL_RESOURCE_ATTRIBUTES` adds your own labels, such as `deployment.environment.name=staging`. The app does not read `OTEL_TRACES_EXPORTER`, `OTEL_METRICS_EXPORTER`, `OTEL_LOGS_EXPORTER`, or `OTEL_EXPORTER_OTLP_PROTOCOL`: it always sends all three signals over HTTP.

## What OpenTelemetry receives

### Traces

One trace covers one run of the workflow. For an email that is held at screening:

```text
invoke_workflow email_triage    app.outcome=paused
├── screen_email                app.email.risk=injection
│   └── chat gpt-5.4-mini       model and token counts
└── security_review             app.outcome=paused
```

| Span | Attributes |
|---|---|
| `invoke_workflow email_triage` | `app.email.id`, `app.outcome` (`done`, `paused`, or `failed`), `error.type` |
| One for each step, named after it | `app.node`, `app.email.risk` on `screen_email`, `app.outcome=paused` on a review step, `error.type` |
| `chat <model>` | `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `error.type` |

A pause for a person is not an error. When the person decides, the workflow resumes in a new trace. To see both halves, search for the same `app.email.id`.

### Metrics

| Metric | Type | Attributes |
|---|---|---|
| `app.workflow.duration` (seconds) | Histogram | `app.outcome` |
| `app.email.screened` | Counter | `app.email.risk` |
| `app.review.decisions` | Counter | `app.review.stage`, `app.review.decision` |
| `gen_ai.client.inference.duration` (seconds) | Histogram | Model attributes, `error.type` |
| `gen_ai.client.inference.usage.input_tokens` | Counter | Model attributes |
| `gen_ai.client.inference.usage.output_tokens` | Counter | Model attributes |

Your backend may rename them. Prometheus shows `app.workflow.duration` as `app_workflow_duration_seconds`.

Names that start with `gen_ai.` follow the [OpenTelemetry GenAI semantic conventions](https://github.com/open-telemetry/semantic-conventions-genai), which are still marked as in development and can change. Names that start with `app.` belong to this project. The step spans are also our own design.

### Logs

Log lines from the app's own loggers (`email_agent.*`) are exported, from `INFO` up:

| Line | Level | From | Has a trace ID |
|---|---|---|---|
| `Worker started` | Info | `worker` | No |
| `Email <id> run ended: paused` or `done` | Info | `worker` | Yes |
| `Email <id> run failed: <error type>` | Error | `worker` | Yes |
| `Email <id> failed` | Error | `worker` | No |
| `Email <id> gave up after 3 attempts at: <step>` | Warning | `worker` | No |
| `Email <id> draft approved`, `edited`, or `rejected` | Info | `web` | No |
| `Email <id> security hold released` or `dismissed` | Info | `web` | No |

Warnings from the guard, web search, mail server, and LangSmith feedback are exported too. Web server access logs are not.

For exceptions, only the type (`exception.type`) is exported. The message and traceback stay in the container output, because they can quote an email.

### What is left out

- Email bodies, subjects, addresses, prompts, drafts, and model replies are never exported. `tests/test_telemetry.py` checks this for spans and exception records.
- Web requests, Postgres queries, mail delivery, and web search calls are not instrumented.
- No dashboards or alerts are included.

## What LangSmith receives

LangSmith records the content of each run: the state going into and out of every step, the prompts, and the model replies. To turn it on, see [Tracing](../README.md#tracing). Email addresses, phone numbers, card numbers, and US Social Security numbers are masked first. Names and other text are not.

The screenshots show a test email that tries to give the system instructions.

The model call in `screen_email`, with the prompt, the reply, the time, and the token count:

![LangSmith run tree with the model call selected, showing the email sent to the model and its JSON verdict with injection set to true](screenshots/langsmith-model-call.png)

The `security_review` step, which pauses for a person, with the state it received:

![LangSmith run tree with security_review selected, showing the email fields, a masked sender address, and a screening risk of injection](screenshots/langsmith-paused-step.png)

## Compare the two

| | OpenTelemetry | LangSmith |
|---|---|---|
| Turned on by | An `OTEL_EXPORTER_OTLP_*` endpoint | `LANGSMITH_TRACING=true` and an API key |
| Sends | Names, timings, counts, IDs, and error types | All of that plus masked email text, prompts, and replies |
| Metrics and logs from the app | Yes | No |
| Review decisions | A counter | Feedback on the run that wrote the draft |
| Good for | Health, speed, cost trends, and alerts | Debugging one email, evaluating prompts, and datasets |

When both are on, each LangSmith run has `otel_trace_id` in its metadata, so you can move from a run to the matching trace. Both also carry the email ID.

LangSmith can [send and receive OpenTelemetry data](https://docs.langchain.com/langsmith/trace-with-opentelemetry) itself. This app does not use that. It keeps the two paths separate so that email text does not reach your general monitoring backend.
