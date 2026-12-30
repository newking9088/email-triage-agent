"""Exercise the mail-to-review flow with a fake model and mail server."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from email_agent import agent, mail, web
from tests.test_agent import FakeModel

MESSAGE = {
    "email_id": "abc",
    "sender_email": "customer@example.com",
    "subject": "Color",
    "body": "Is this available in blue?",
    "message_id": "1@example.com",
    "reply_to": None,
}


class WebTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        environment = {
            "EMAIL_AGENT_DB": str(Path(directory.name) / "web.sqlite"),
            "SMTP_HOST": "mail.test",
            "POLL_SECONDS": "3600",
        }
        for patcher in (
            patch.dict(os.environ, environment),
            patch.object(agent, "llm", FakeModel()),
            patch.object(mail, "inbound_ids", lambda: ["abc"]),
            patch.object(mail, "read", lambda _: dict(MESSAGE)),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop("DATABASE_URL", None)
        os.environ.pop("AUTO_SEND", None)
        os.environ.pop("TAVILY_API_KEY", None)
        sender = patch.object(mail, "send")
        self.send = sender.start()
        self.addCleanup(sender.stop)
        client = TestClient(web.app)
        self.client = client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        self.inbox = web.app.state.inbox

    def status(self):
        return self.client.get("/api/emails").json()[0]["status"]

    def approve(self, body=None):
        return self.client.post("/api/emails/abc/approve", json=body or {})

    def test_mail_waits_for_review_and_is_processed_once(self):
        self.inbox.poll()
        self.inbox.poll()
        self.assertEqual(len(self.client.get("/api/emails").json()), 1)
        self.assertEqual(self.status(), "waiting")
        self.send.assert_not_called()

    def test_approving_twice_sends_one_reply(self):
        self.inbox.poll()
        self.assertEqual(self.approve({"response": "Edited"}).json()["status"], "sent")
        self.assertEqual(self.approve().status_code, 409)
        self.send.assert_called_once_with(
            "support@example.com", "customer@example.com", "Re: Color", "Edited", "1@example.com"
        )

    def test_rejecting_sends_nothing(self):
        self.inbox.poll()
        response = self.client.post("/api/emails/abc/reject", json={})
        self.assertEqual(response.json()["status"], "rejected")
        self.send.assert_not_called()

    def test_flagged_email_is_released_then_approved(self):
        agent.llm.risk = "injection"
        self.inbox.poll()
        self.assertEqual(self.status(), "flagged")
        self.assertEqual(self.approve().status_code, 409)
        released = self.client.post("/api/emails/abc/release", json={}).json()
        self.assertEqual((released["status"], released["risk"]), ("waiting", "injection"))
        self.send.assert_not_called()
        self.assertEqual(self.approve().json()["status"], "sent")

    def test_dismissed_email_stays_dismissed(self):
        agent.llm.risk = "phishing"
        self.inbox.poll()
        response = self.client.post("/api/emails/abc/dismiss", json={})
        self.assertEqual(response.json()["status"], "dismissed")
        self.inbox.poll()
        self.assertEqual(self.status(), "dismissed")
        self.send.assert_not_called()

    def test_failure_after_release_is_retried(self):
        agent.llm.risk = "injection"
        self.inbox.poll()
        with patch.object(FakeModel, "invoke", side_effect=ValueError("model down")):
            with self.assertLogs("email_agent.web", "ERROR"):
                response = self.client.post("/api/emails/abc/release", json={})
        self.assertEqual(response.status_code, 502)
        self.inbox.poll()
        self.assertEqual(self.status(), "waiting")

    def test_failed_send_is_retried_by_the_poller(self):
        self.inbox.poll()
        self.send.side_effect = OSError("down")
        self.assertEqual(self.approve().status_code, 502)
        self.assertEqual(self.status(), "processing")
        self.send.side_effect = None
        self.inbox.poll()
        self.assertEqual(self.status(), "sent")

    def test_gives_up_after_repeated_failures(self):
        with patch.object(FakeModel, "invoke", side_effect=RuntimeError("model down")) as invoke:
            with self.assertLogs("email_agent.inbox", "ERROR"):
                for _ in range(5):
                    self.inbox.poll()
        self.assertEqual(invoke.call_count, 3)
        self.assertEqual(self.status(), "failed")

    def test_other_host_names_are_refused(self):
        response = self.client.get("/api/emails", headers={"host": "attacker.example"})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
