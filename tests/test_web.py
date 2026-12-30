"""Exercise the review API together with the worker."""

import unittest

from fastapi.testclient import TestClient

from email_agent import agent, web
from tests.support import DatabaseTestCase


class WebTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        client = TestClient(web.app)
        self.client = client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)

    def post(self, action, body=None):
        return self.client.post(f"/api/emails/{self.id}/{action}", json=body or {}).status_code

    def status(self):
        emails = self.client.get("/api/emails").json()
        return next(email["status"] for email in emails if email["id"] == self.id)

    def test_mail_waits_for_review_and_is_processed_once(self):
        self.receive()
        self.work()
        self.assertEqual(self.status(), "waiting")
        self.assertEqual((len(agent.llm.prompts), self.mailbox.sent), (1, []))

    def test_approving_twice_sends_one_reply(self):
        self.receive()
        self.assertEqual(self.post("approve", {"response": "Edited"}), 202)
        self.assertEqual(self.post("approve"), 409)
        self.assertEqual(self.status(), "processing")
        self.work()
        self.assertEqual(self.post("approve"), 409)
        self.work()
        self.assertEqual(self.status(), "sent")
        self.assertEqual([message["body"] for message in self.mailbox.sent], ["Edited"])

    def test_rejecting_sends_nothing(self):
        self.receive()
        self.post("reject")
        self.work()
        self.assertEqual((self.status(), self.mailbox.sent), ("rejected", []))

    def test_flagged_email_is_released_then_approved(self):
        agent.llm.risk = "injection"
        self.receive()
        self.assertEqual(self.status(), "flagged")
        self.assertEqual(self.post("approve"), 409)
        self.assertEqual(self.post("release"), 202)
        self.work()
        self.assertEqual((self.status(), self.mailbox.sent), ("waiting", []))
        self.assertEqual(self.post("release"), 409)
        self.post("approve")
        self.work()
        self.assertEqual(self.status(), "sent")

    def test_dismissed_email_stays_dismissed(self):
        agent.llm.risk = "phishing"
        self.receive()
        self.post("dismiss")
        self.work()
        self.work()
        self.assertEqual((self.status(), self.mailbox.sent), ("dismissed", []))

    def test_only_a_failed_email_can_be_retried(self):
        self.receive()
        self.assertEqual(self.post("retry"), 409)
        self.assertEqual(self.post("send-again"), 409)

    def test_our_own_mail_is_skipped(self):
        self.receive(sender="support@example.com")
        self.assertEqual(agent.llm.prompts, [])
        self.assertNotIn(self.id, [email["id"] for email in self.client.get("/api/emails").json()])

    def test_other_host_names_are_refused(self):
        response = self.client.get("/api/emails", headers={"host": "attacker.example"})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
