"""Check replay and the step history against a real database."""

import os
import unittest
from unittest.mock import patch

from langchain_core.messages import AIMessage

from email_agent import agent, service
from email_agent.replay import STEPS, replay
from tests.support import DatabaseTestCase
from tests.test_agent import FakeModel


class ReplayTests(DatabaseTestCase):
    def finish(self):
        agent.llm.classification = {**agent.llm.classification, "intent": "bug"}
        self.receive()
        service.decide(self.graph, self.id, True)
        self.work()

    def snapshot(self):
        return [
            (item.config, item.values, item.next)
            for item in self.graph.get_state_history(service.config(self.id))
        ]

    def test_every_step_can_be_replayed_without_touching_the_original(self):
        self.finish()
        before = self.snapshot()
        for step in STEPS:
            with patch.object(FakeModel, "reply", AIMessage(content=f"New {step}")):
                original, new, thread_id = replay(self.graph, self.id, step)
            self.assertEqual(original["draft_response"], "Draft reply")
            self.assertEqual(new["draft_response"], f"New {step}")
            self.assertEqual(new["ticket_id"], original["ticket_id"])
            self.assertNotIn("status", new)
            waiting = self.graph.get_state(service.config(thread_id)).next
            self.assertEqual(waiting, ("human_review",))
        self.assertEqual(self.snapshot(), before)
        self.work()
        self.assertEqual(len(self.mailbox.sent), 1)

    def test_replay_never_sends_even_when_review_is_skipped(self):
        self.receive()
        os.environ["AUTO_SEND"] = "true"
        _, _, thread_id = replay(self.graph, self.id, "write_response")
        waiting = self.graph.get_state(service.config(thread_id)).next
        self.assertEqual((waiting, self.mailbox.sent), (("send_reply",), []))

    def test_earlier_steps_are_not_run_again(self):
        self.receive()
        with patch.object(FakeModel, "with_structured_output", side_effect=AssertionError):
            replay(self.graph, self.id, "write_response")

    def test_unknown_email_or_step_is_refused(self):
        with self.assertRaisesRegex(ValueError, "no saved email"):
            replay(self.graph, "missing", "write_response")
        agent.llm.risk = "injection"
        self.receive()
        with self.assertRaisesRegex(ValueError, "never reached"):
            replay(self.graph, self.id, "write_response")

    def test_history_shows_a_failure_without_its_text(self):
        with patch.object(FakeModel, "invoke", side_effect=RuntimeError("secret text")):
            with self.assertLogs("email_agent.worker", "ERROR"):
                self.receive()
        rows = service.history(self.graph, self.id)
        self.assertEqual(rows[-1]["step"], "write_response")
        self.assertEqual(rows[-1]["outcome"], "failed: RuntimeError")
        self.assertNotIn("secret", str(rows))
        service.retry(self.id)
        self.work()
        rows = service.history(self.graph, self.id)
        self.assertEqual(
            [(row["step"], row["outcome"]) for row in rows],
            [
                ("screen_email", "finished"),
                ("classify_intent", "finished"),
                ("search_documentation", "finished"),
                ("write_response", "finished after an error"),
                ("human_review", "waiting for a person"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
