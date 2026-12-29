"""Exercise routing, search and saved review without provider requests."""

import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from email_agent import agent, cli
from email_agent.search import search, web_search

HARMLESS = {"intent": "question", "urgency": "low", "topic": "colour", "summary": "colour"}


class FakeModel:
    """Return a fixed classification and draft."""

    def __init__(self, classification=HARMLESS):
        self.classification = classification

    def with_structured_output(self, schema):
        return RunnableLambda(lambda _: self.classification)

    def invoke(self, prompt):
        return AIMessage(content="Draft reply")


class AgentTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = str(Path(directory.name) / "test.sqlite")
        for patcher in (patch.object(agent, "llm", FakeModel()), patch.dict(os.environ)):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop("AUTO_SEND", None)
        os.environ.pop("TAVILY_API_KEY", None)

    def submit(self, text="Is this available in blue?", email_id="one"):
        output = StringIO()
        with cli.open_graph(self.database) as graph, redirect_stdout(output):
            result = cli.submit(graph, text, "customer@example.com", email_id)
        return result, output.getvalue()

    def decide(self, approved, **kwargs):
        output = StringIO()
        with cli.open_graph(self.database) as graph, redirect_stdout(output):
            cli.decide(graph, "one", approved, **kwargs)
        return output.getvalue()

    def test_every_reply_pauses_by_default(self):
        result, output = self.submit()
        self.assertIn("__interrupt__", result)
        self.assertNotIn("Sending reply", output)

    def test_auto_send_sends_only_low_risk_email(self):
        os.environ["AUTO_SEND"] = "true"
        result, output = self.submit()
        self.assertNotIn("__interrupt__", result)
        self.assertIn("Sending reply", output)
        result, _ = self.submit("I want a refund", email_id="two")
        self.assertIn("__interrupt__", result)

    def test_other_auto_send_values_still_pause(self):
        for value in ("", "false", "1", "yes"):
            os.environ["AUTO_SEND"] = value
            self.assertTrue(agent.requires_review(HARMLESS, "Is this blue?"), value)

    def test_paused_email_survives_reopening_the_database(self):
        self.submit()
        with cli.open_graph(self.database) as graph:
            self.assertEqual([item["email_id"] for item in cli.pending(graph)], ["one"])
        output = self.decide(True, edited_response="Edited reply")
        self.assertIn("Edited reply", output)
        with cli.open_graph(self.database) as graph:
            self.assertEqual(cli.pending(graph), [])

    def test_rejection_sends_nothing(self):
        self.submit()
        self.assertNotIn("Sending reply", self.decide(False))

    def test_only_boolean_true_approves(self):
        self.submit()
        self.assertNotIn("Sending reply", self.decide("false"))

    def test_duplicate_and_unknown_ids_are_refused(self):
        self.submit()
        with self.assertRaises(ValueError):
            self.submit()
        with cli.open_graph(self.database) as graph, self.assertRaises(ValueError):
            cli.decide(graph, "missing", True)

    def test_readme_diagram_matches_the_graph(self):
        readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn(agent.builder.compile().get_graph().draw_mermaid().strip(), readme)

    def test_web_search_is_off_without_a_key(self):
        with patch("urllib.request.urlopen") as urlopen:
            self.assertEqual(web_search("colour"), [])
        urlopen.assert_not_called()

    def test_web_results_always_need_review(self):
        os.environ.update(AUTO_SEND="true", TAVILY_API_KEY="test-key")
        body = BytesIO(b'{"results": [{"url": "https://example.com", "content": "Blue"}]}')
        with patch("urllib.request.urlopen", return_value=body):
            result, output = self.submit()
        self.assertIn("__interrupt__", result)
        self.assertNotIn("Sending reply", output)

    def test_web_search_failure_is_not_fatal(self):
        os.environ["TAVILY_API_KEY"] = "test-key"
        with patch("urllib.request.urlopen", side_effect=OSError("down")):
            with self.assertLogs("email_agent.search", "WARNING"):
                self.assertEqual(web_search("colour"), [])

    def test_ticket_only_for_bugs_and_search_for_every_email(self):
        for intent in ("question", "bug", "complex"):
            agent.llm.classification = {**HARMLESS, "intent": intent}
            result, _ = self.submit(email_id=intent)
            self.assertIsNotNone(result.get("search_results"), intent)
            self.assertEqual(bool(result.get("ticket_id")), intent != "question", intent)

    def test_search_returns_relevant_sections_or_nothing(self):
        self.assertTrue(search("The export button does nothing")[0].startswith("Export problems"))
        self.assertEqual(search("zebra"), [])


if __name__ == "__main__":
    unittest.main()
