"""Check what OpenTelemetry receives, using in-memory exporters and a fake model."""

import logging
import os
import unittest
from unittest.mock import patch

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from email_agent import agent, telemetry, tracing
from tests.test_agent import FakeModel

try:
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import InMemoryMetricReader
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
        InMemorySpanExporter,
    )
except ImportError:
    TracerProvider = None

SECRET = "Is the SECRET-PHRASE plan available?"


class SwitchTests(unittest.TestCase):
    def test_off_until_an_endpoint_is_set(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(telemetry.enabled())
            os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] = "http://collector:4318"
            self.assertTrue(telemetry.enabled())
            os.environ["OTEL_SDK_DISABLED"] = "true"
            self.assertFalse(telemetry.enabled())

    def test_exception_text_is_not_exported(self):
        try:
            raise ValueError(SECRET)
        except ValueError as error:
            record = logging.LogRecord(
                "email_agent", 40, "", 0, "Failed", (), (ValueError, error, error.__traceback__)
            )
        safe = telemetry.without_exception_text(record)
        self.assertIsNone(safe.exc_info)
        self.assertEqual(getattr(safe, "exception.type"), "ValueError")
        self.assertNotIn(SECRET, str(safe.__dict__))


class LogTests(unittest.TestCase):
    def test_info_lines_are_exported_and_warnings_stay_on_the_console(self):
        records = []
        handler = logging.Handler()
        handler.emit = records.append
        logger, root = logging.getLogger("email_agent"), logging.getLogger()
        self.addCleanup(logger.setLevel, logger.level)
        self.addCleanup(logger.removeHandler, handler)
        with patch.object(root, "handlers", []):
            logger.setLevel(logging.NOTSET)
            telemetry.export_logs(handler)
            logging.getLogger("email_agent.web").info("decided")
            self.assertTrue(root.handlers, "the console needs a handler too")
        self.assertEqual([record.getMessage() for record in records], ["decided"])


@unittest.skipUnless(TracerProvider, "install the otel extra to run these tests")
class ExportTests(unittest.TestCase):
    def setUp(self):
        self.spans = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(self.spans))
        self.reader = InMemoryMetricReader()
        meter = MeterProvider(metric_readers=[self.reader]).get_meter("test")
        telemetry.install(provider.get_tracer("test"), meter)
        self.addCleanup(telemetry.install, None, None)

    def run_email(self, model):
        graph = agent.builder.compile(checkpointer=InMemorySaver())
        email = {"email_content": SECRET, "sender_email": "a@example.com", "email_id": "one"}
        with patch.object(agent, "llm", model), patch.dict(os.environ, {"TAVILY_API_KEY": ""}):
            with telemetry.workflow("one") as run:
                settings = {"configurable": {"thread_id": "one"}, **tracing.run_config("one")}
                result = graph.invoke(email, settings)
                run.outcome = "paused" if "__interrupt__" in result else "done"
        return {span.name: span for span in self.spans.get_finished_spans()}

    def metric_names(self):
        data = self.reader.get_metrics_data()
        return {
            metric.name
            for resource in data.resource_metrics
            for scope in resource.scope_metrics
            for metric in scope.metrics
        }

    def test_a_pause_is_not_an_error_and_no_email_text_is_exported(self):
        spans = self.run_email(FakeModel(risk="injection"))
        root = spans["invoke_workflow email_triage"]
        self.assertEqual(root.attributes["app.outcome"], "paused")
        self.assertEqual(spans["screen_email"].attributes["app.email.risk"], "injection")
        self.assertEqual(spans["security_review"].attributes["app.outcome"], "paused")
        self.assertEqual(spans["security_review"].parent.span_id, root.context.span_id)
        for span in spans.values():
            self.assertTrue(span.status.is_ok or span.status.status_code.name == "UNSET")
            self.assertNotIn("SECRET-PHRASE", span.to_json())
        self.assertLessEqual({"app.workflow.duration", "app.email.screened"}, self.metric_names())

    def test_a_failure_records_the_type_and_not_the_message(self):
        class Broken(FakeModel):
            def invoke(self, prompt):
                raise ValueError(SECRET)

        with self.assertRaises(ValueError):
            self.run_email(Broken())
        spans = {span.name: span for span in self.spans.get_finished_spans()}
        self.assertEqual(spans["write_response"].attributes["error.type"], "ValueError")
        for span in spans.values():
            self.assertNotIn("SECRET-PHRASE", span.to_json())

    def test_a_model_call_gets_a_span_and_token_counts(self):
        usage = {"input_tokens": 7, "output_tokens": 3, "total_tokens": 10}
        model = GenericFakeChatModel(messages=iter([AIMessage(SECRET, usage_metadata=usage)]))
        model.invoke(SECRET, {"callbacks": telemetry.callbacks()})
        (span,) = self.spans.get_finished_spans()
        self.assertTrue(span.name.startswith("chat "))
        self.assertEqual(span.attributes["gen_ai.usage.input_tokens"], 7)
        self.assertNotIn("SECRET-PHRASE", span.to_json())
        self.assertIn("gen_ai.client.inference.duration", self.metric_names())
        (scope,) = self.reader.get_metrics_data().resource_metrics[0].scope_metrics
        duration = next(m for m in scope.metrics if m.name.endswith("inference.duration"))
        self.assertLess(duration.data.data_points[0].explicit_bounds[0], 1)


if __name__ == "__main__":
    unittest.main()
