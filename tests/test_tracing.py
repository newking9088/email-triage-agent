"""Check masking and review feedback without calling LangSmith."""

import copy
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from email_agent import agent, service, tracing
from tests.test_agent import FakeModel


class MaskTests(unittest.TestCase):
    def test_personal_data_is_masked_in_nested_values(self):
        data = {"messages": [{"content": "I am ann.lee@mail.example.com, call (555) 010-0199"}]}
        self.assertEqual(
            tracing.mask(data), {"messages": [{"content": "I am [email], call [phone]"}]}
        )
        for text, expected in (
            ("Card 4111 1111 1111 1111.", "Card [card]."),
            ("Card 4111-1111-1111-1111", "Card [card]"),
            ("SSN 123-45-6789", "SSN [ssn]"),
            ("Call +1 555-010-0199", "Call [phone]"),
        ):
            self.assertEqual(tracing.mask({"text": text}), {"text": expected})

    def test_ordinary_text_and_ids_are_kept(self):
        for text in (
            "I was charged $5,000 on 2026-12-29",
            "019b6c1e-1234-7890-8123-123456789012",
            "Error 500 on request 12345",
        ):
            self.assertEqual(tracing.mask({"text": text}), {"text": text})

    def test_client_masks_inputs_outputs_errors_and_metadata(self):
        client = tracing.Client(api_key="test", anonymizer=tracing.mask, auto_batch_tracing=False)
        value = {"text": "ann@example.com"}
        run = {
            "inputs": value,
            "outputs": copy.deepcopy(value),
            "error": "ann@example.com",
            "extra": {"metadata": copy.deepcopy(value)},
        }
        self.assertNotIn("ann@example.com", str(client._run_transform(run)))
        self.assertEqual(value, {"text": "ann@example.com"})  # the workflow's data is untouched

    def test_no_client_is_created_when_tracing_is_off(self):
        with patch.object(tracing, "tracing_is_enabled", return_value=False):
            with patch.object(tracing.langsmith, "configure") as configure:
                tracing.configure()
        configure.assert_not_called()


class DecisionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = str(Path(directory.name) / "test.sqlite")
        for patcher in (patch.object(agent, "llm", FakeModel()), patch.dict(os.environ)):
            patcher.start()
            self.addCleanup(patcher.stop)
        for name in ("AUTO_SEND", "TAVILY_API_KEY", "SMTP_HOST"):
            os.environ.pop(name, None)

    def test_feedback_goes_to_the_run_that_wrote_the_draft(self):
        cases = {
            "approved": (True, "Draft reply"),
            "edited": (True, "Other"),
            "rejected": (False, None),
        }
        with service.open_graph(self.database) as graph:
            for expected, (approved, text) in cases.items():
                service.submit(graph, "Is it blue?", "customer@example.com", expected)
                saved = graph.get_state(service.config(expected)).metadata
                self.assertEqual(saved["email_id"], expected)
                with (
                    patch.object(tracing, "tracing_is_enabled", return_value=True),
                    patch.object(tracing.threading, "Thread") as thread,
                    patch("builtins.print"),
                ):
                    # Only the feedback call sees tracing as enabled
                    snapshot = graph.get_state(service.config(expected))
                    tracing.record_decision(snapshot, approved, text)
                self.assertEqual(
                    thread.call_args.kwargs["args"], (saved["trace_run_id"], expected)
                )

    def test_langsmith_failure_is_only_logged(self):
        client = SimpleNamespace(read_project=None)
        with patch.object(tracing.langsmith.run_trees, "get_cached_client", return_value=client):
            with self.assertLogs("email_agent.tracing", "WARNING"):
                tracing._send_feedback("id", "approved")


if __name__ == "__main__":
    unittest.main()
