"""OpenTelemetry export: off until an OTLP endpoint is set, and never any email text.

Set the standard OTEL_EXPORTER_OTLP_* variables to turn it on. See docs/opentelemetry.md.
LangSmith tracing (tracing.py) is separate and works with or without this.
"""

import copy
import logging
import os
import time
import uuid
from contextlib import contextmanager
from importlib.metadata import version

from langchain_core.callbacks import BaseCallbackHandler
from langgraph.errors import GraphBubbleUp

SERVICE_NAME = "email-triage"
# The SDK's default histogram buckets suit milliseconds, and these durations are in seconds
_SECONDS = [0.01, 0.02, 0.04, 0.08, 0.16, 0.32, 0.64, 1.28, 2.56, 5.12, 10.24, 20.48, 40.96, 81.92]
_ENDPOINTS = [
    f"OTEL_EXPORTER_OTLP_{signal}ENDPOINT" for signal in ("", "TRACES_", "METRICS_", "LOGS_")
]

_tracer = None
_instruments: dict = {}


def enabled() -> bool:
    """Report whether the environment asks for OpenTelemetry export."""
    if os.getenv("OTEL_SDK_DISABLED", "").strip().lower() == "true":
        return False
    return any(os.getenv(name, "").strip() for name in _ENDPOINTS)


def configure() -> None:
    """Start exporting traces, metrics and logs. The SDK reads its settings from OTEL_*."""
    if _tracer is not None or not enabled():
        return
    try:
        from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
            OTLPMetricExporter,
        )
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.instrumentation.logging.handler import LoggingHandler
        from opentelemetry.sdk.logs import LoggerProvider
        from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        logging.getLogger(__name__).warning(
            "An OTLP endpoint is set but OpenTelemetry is not installed: uv sync --extra otel"
        )
        return

    # The instance ID keeps the web and worker processes' metrics apart
    attributes = {"service.instance.id": str(uuid.uuid4())}
    # Set the default name only if the environment does not give one
    if "service.name=" not in os.getenv("OTEL_RESOURCE_ATTRIBUTES", ""):
        attributes["service.name"] = os.getenv("OTEL_SERVICE_NAME", SERVICE_NAME)
    if "service.version=" not in os.getenv("OTEL_RESOURCE_ATTRIBUTES", ""):
        attributes["service.version"] = version("email-triage-agent")
    resource = Resource.create(attributes)
    traces = TracerProvider(resource=resource)
    traces.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    metrics = MeterProvider(
        resource=resource,
        metric_readers=[PeriodicExportingMetricReader(OTLPMetricExporter())],
    )
    logs = LoggerProvider(resource=resource)
    logs.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    install(traces.get_tracer(__name__), metrics.get_meter(__name__))

    handler = LoggingHandler(logger_provider=logs)
    export_logs(handler)


def export_logs(handler: logging.Handler) -> None:
    """Send this app's log lines, from INFO up, to the handler and keep them on the console."""
    # Without a console handler, adding one below would silence warnings. No-op if one exists.
    logging.basicConfig(format="%(levelname)s %(name)s: %(message)s")
    handler.addFilter(without_exception_text)
    logger = logging.getLogger("email_agent")
    if logger.level == logging.NOTSET:
        logger.setLevel(logging.INFO)
    logger.addHandler(handler)


def install(tracer, meter) -> None:
    """Use this tracer and meter. Passing None for both turns telemetry off."""
    global _tracer
    _tracer = tracer
    _instruments.clear()
    if meter is None:
        return
    _instruments.update(
        model_duration=meter.create_histogram(
            "gen_ai.client.inference.duration",
            unit="s",
            explicit_bucket_boundaries_advisory=_SECONDS,
        ),
        input_tokens=meter.create_counter(
            "gen_ai.client.inference.usage.input_tokens", unit="{token}"
        ),
        output_tokens=meter.create_counter(
            "gen_ai.client.inference.usage.output_tokens", unit="{token}"
        ),
        workflow_duration=meter.create_histogram(
            "app.workflow.duration", unit="s", explicit_bucket_boundaries_advisory=_SECONDS
        ),
        screened=meter.create_counter("app.email.screened"),
        decisions=meter.create_counter("app.review.decisions"),
    )


def without_exception_text(record: logging.LogRecord) -> logging.LogRecord:
    """Keep an exception's type and drop its message and traceback, which can quote an email."""
    record = copy.copy(record)
    if record.exc_info and record.exc_info[0]:
        setattr(record, "exception.type", record.exc_info[0].__name__)
    record.exc_info = record.exc_text = record.stack_info = None
    return record


def review_decision(stage: str, decision: str) -> None:
    """Count what a person chose."""
    if _instruments:
        _instruments["decisions"].add(1, {"app.review.stage": stage, "app.review.decision": decision})


class Run:
    """The outcome of one workflow run, set by the caller."""

    outcome = "done"


@contextmanager
def workflow(email_id: str):
    """Span and time one run of the workflow."""
    run = Run()
    if _tracer is None:
        yield run
        return
    started = time.perf_counter()
    # An exception's message can quote the email, so the SDK must not record it
    with _tracer.start_as_current_span(
        "invoke_workflow email_triage",
        attributes={"gen_ai.operation.name": "invoke_workflow", "app.email.id": email_id},
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield run
        except BaseException as error:
            run.outcome = "failed"
            _mark_failed(span, error)
            raise
        finally:
            span.set_attribute("app.outcome", run.outcome)
            _instruments["workflow_duration"].record(
                time.perf_counter() - started, {"app.outcome": run.outcome}
            )


def trace_id() -> str:
    """Return the current OpenTelemetry trace ID, or an empty string."""
    if _tracer is None:
        return ""
    from opentelemetry import trace

    context = trace.get_current_span().get_span_context()
    return format(context.trace_id, "032x") if context.is_valid else ""


def _mark_failed(span, error: BaseException) -> None:
    from opentelemetry.trace import StatusCode

    span.set_attribute("error.type", type(error).__name__)
    span.set_status(StatusCode.ERROR)


class SpanHandler(BaseCallbackHandler):
    """Make a span for each workflow node and model call. Inputs and outputs are not read."""

    # Run in the caller's context, so the workflow span is the parent
    run_inline = True

    def __init__(self) -> None:
        """Track open spans by run ID."""
        self._spans: dict = {}  # run ID to (span, start time, model attributes)
        self._parents: dict = {}  # run ID to parent run ID, including runs without a span

    def _start(self, run_id, parent_run_id, name: str, attributes: dict, model=None) -> None:
        from opentelemetry import trace

        parent = parent_run_id
        while parent is not None and parent not in self._spans:
            parent = self._parents.get(parent)
        context = trace.set_span_in_context(self._spans[parent][0]) if parent else None
        span = _tracer.start_span(name, context=context, attributes=attributes)
        self._spans[run_id] = (span, time.perf_counter(), model)

    def _end(self, run_id, error: BaseException | None = None):
        self._parents.pop(run_id, None)
        entry = self._spans.pop(run_id, None)
        if entry is None:
            return None
        span, started, model = entry
        # A pause for a person arrives as an exception, but it is not a failure
        if isinstance(error, GraphBubbleUp):
            span.set_attribute("app.outcome", "paused")
        elif error is not None:
            _mark_failed(span, error)
        if model is not None:
            failed = {"error.type": type(error).__name__} if error else {}
            _instruments["model_duration"].record(time.perf_counter() - started, model | failed)
        span.end()
        return entry

    def on_chain_start(
        self, serialized, inputs, *, run_id, parent_run_id=None, metadata=None, **kwargs
    ):
        """Start a span when a workflow node starts."""
        self._parents[run_id] = parent_run_id
        node = (metadata or {}).get("langgraph_node")
        # Chains inside a node share its metadata, so match on the name too
        if node and kwargs.get("name") == node:
            self._start(run_id, parent_run_id, node, {"app.node": node})

    def on_chain_end(self, outputs, *, run_id, **kwargs):
        """End a node span and count the screening result."""
        update = getattr(outputs, "update", None)
        if run_id in self._spans and isinstance(update, dict) and "screening" in update:
            risk = update["screening"]["risk"]
            self._spans[run_id][0].set_attribute("app.email.risk", risk)
            _instruments["screened"].add(1, {"app.email.risk": risk})
        self._end(run_id)

    def on_chain_error(self, error, *, run_id, **kwargs):
        """End a node span as paused or failed."""
        self._end(run_id, error)

    def on_chat_model_start(
        self, serialized, messages, *, run_id, parent_run_id=None, metadata=None, **kwargs
    ):
        """Start a span for a model call."""
        metadata = metadata or {}
        model = metadata.get("ls_model_name", "unknown")
        attributes = {
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": metadata.get("ls_provider", "unknown"),
            "gen_ai.request.model": model,
        }
        self._start(run_id, parent_run_id, f"chat {model}", attributes, model=attributes)

    def on_llm_end(self, response, *, run_id, **kwargs):
        """End a model span and count its tokens."""
        entry = self._spans.get(run_id)
        if entry:
            span, _, model = entry
            message = getattr(response.generations[0][0], "message", None)
            usage = getattr(message, "usage_metadata", None) or {}
            for kind in ("input_tokens", "output_tokens"):
                if kind in usage:
                    span.set_attribute(f"gen_ai.usage.{kind}", usage[kind])
                    _instruments[kind].add(usage[kind], model)
        self._end(run_id)

    def on_llm_error(self, error, *, run_id, **kwargs):
        """End a model span as failed."""
        self._end(run_id, error)


def callbacks() -> list:
    """Return the handlers to attach to a workflow run."""
    return [SpanHandler()] if _tracer is not None else []
