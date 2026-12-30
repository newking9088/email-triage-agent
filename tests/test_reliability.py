"""Failure drills: outages, crashes, double clicks and several workers."""

import smtplib
import threading
import unittest
import urllib.error
from unittest.mock import patch

import httpx
import openai

from email_agent import agent, jobs, mail, service, store, worker
from email_agent.errors import DeliveryUnknownError, is_temporary
from tests.support import Crash, DatabaseTestCase
from tests.test_agent import FakeModel

REQUEST = httpx.Request("POST", "https://api.example.com")


def api_error(kind, status):
    return kind("error", response=httpx.Response(status, request=REQUEST), body=None)


class RetryRuleTests(unittest.TestCase):
    def test_temporary_errors(self):
        for error in (
            openai.APITimeoutError(REQUEST),
            openai.APIConnectionError(request=REQUEST),
            api_error(openai.RateLimitError, 429),
            api_error(openai.InternalServerError, 503),
            ConnectionRefusedError(),
            TimeoutError(),
            smtplib.SMTPServerDisconnected(),
            smtplib.SMTPDataError(451, b"try later"),
            smtplib.SMTPRecipientsRefused({"a@example.com": (450, b"busy")}),
            urllib.error.URLError("down"),
            urllib.error.HTTPError("u", 503, "", {}, None),
            DeliveryUnknownError(),
        ):
            self.assertTrue(is_temporary(error), repr(error))

    def test_permanent_errors(self):
        for error in (
            api_error(openai.AuthenticationError, 401),
            api_error(openai.BadRequestError, 400),
            smtplib.SMTPDataError(554, b"refused"),
            smtplib.SMTPRecipientsRefused({"a@example.com": (550, b"unknown")}),
            urllib.error.HTTPError("u", 404, "", {}, None),
            ValueError(),
            KeyError(),
        ):
            self.assertFalse(is_temporary(error), repr(error))


class SendTests(unittest.TestCase):
    def send(self, error):
        with patch.dict("os.environ", SMTP_HOST="mail.test"), patch("smtplib.SMTP") as smtp:
            smtp.return_value.send_message.side_effect = error
            mail.send("a@example.com", "b@example.com", "Hi", "Text", message_id="1@example.com")
            return smtp.return_value.send_message.call_args.args[0]

    def test_message_id_is_fixed(self):
        self.assertEqual(self.send(None)["Message-ID"], "<1@example.com>")

    def test_only_a_broken_connection_is_unknown(self):
        for error in (smtplib.SMTPServerDisconnected(), TimeoutError(), ConnectionResetError()):
            with self.assertRaises(DeliveryUnknownError):
                self.send(error)
        with self.assertRaises(smtplib.SMTPDataError):
            self.send(smtplib.SMTPDataError(554, b"refused"))


class DrillTests(DatabaseTestCase):
    def approve(self, text=None):
        service.decide(self.graph, self.id, True, text)
        self.work()

    def test_mail_server_down_then_retry_repeats_no_model_call(self):
        self.receive()
        self.mailbox.before_accept = ConnectionRefusedError()
        with self.assertLogs("email_agent.worker", "ERROR"):
            self.approve("Edited")
        self.assertEqual(self.email()["status"], "failed")
        self.assertEqual(self.email()["error"], "ConnectionRefusedError at: send_reply")
        calls = len(agent.llm.prompts)
        self.work()  # a failed email waits for a person
        self.assertEqual(self.email()["status"], "failed")

        self.mailbox.before_accept = None
        service.retry(self.id)
        self.work()
        self.assertEqual(self.email()["status"], "sent")
        self.assertEqual([message["body"] for message in self.mailbox.sent], ["Edited"])
        self.assertEqual(len(agent.llm.prompts), calls)

    def test_crash_after_the_server_accepted_sends_once(self):
        self.receive()
        self.mailbox.after_accept = Crash()
        with self.assertRaises(Crash):
            self.approve()
        self.assertEqual(self.email()["status"], "processing")
        self.mailbox.after_accept = None
        self.work()
        self.assertEqual(self.email()["status"], "sent")
        self.assertEqual(len(self.mailbox.sent), 1)

    def test_lost_connection_after_accept_sends_once(self):
        self.receive()
        self.mailbox.after_accept = DeliveryUnknownError()
        self.approve()
        self.assertEqual(self.email()["status"], "sent")
        self.assertEqual(len(self.mailbox.sent), 1)

    def test_crash_before_accept_asks_a_person_every_time(self):
        self.receive()
        self.mailbox.before_accept = Crash()
        with self.assertRaises(Crash):
            self.approve()
        self.work()
        self.assertEqual(self.email()["status"], "unconfirmed")

        # The person says to send again, and that attempt crashes too
        service.decide_delivery(self.graph, self.id, True)
        with self.assertRaises(Crash):
            self.work()
        self.mailbox.before_accept = None
        self.work()
        self.assertEqual(self.email()["status"], "unconfirmed")
        self.assertEqual(self.mailbox.sent, [])

        service.decide_delivery(self.graph, self.id, True)
        self.work()
        self.assertEqual(self.email()["status"], "sent")
        self.assertEqual(len(self.mailbox.sent), 1)

    def test_person_can_confirm_that_a_reply_arrived(self):
        self.receive()
        self.mailbox.before_accept = Crash()
        with self.assertRaises(Crash):
            self.approve()
        self.mailbox.before_accept = None
        self.work()
        service.decide_delivery(self.graph, self.id, False)
        self.work()
        self.assertEqual(self.email()["status"], "sent")
        self.assertEqual(self.mailbox.sent, [])

    def test_crash_mid_run_continues_at_the_unfinished_step(self):
        agent.llm.classification = {**agent.llm.classification, "intent": "bug"}
        with patch.object(FakeModel, "invoke", side_effect=Crash()), self.assertRaises(Crash):
            self.receive()
        before = self.graph.get_state(service.config(self.id))
        self.assertEqual(before.next, ("write_response",))
        with patch.object(agent, "screen", side_effect=AssertionError("screened twice")):
            self.work()
        self.assertEqual(self.email()["status"], "waiting")
        self.assertEqual(self.email()["ticket_id"], before.values["ticket_id"])

    def test_repeated_crashes_stop(self):
        with patch.object(FakeModel, "invoke", side_effect=Crash()) as invoke:
            self.mailbox.add(self.id)
            for _ in range(3):
                with self.assertRaises(Crash):
                    self.work()
            self.work()
            self.assertEqual(invoke.call_count, 3)
        self.assertEqual(self.email()["status"], "failed")
        self.assertIn("write_response", self.email()["error"])

    def test_bad_key_fails_at_once_and_a_short_outage_does_not(self):
        bad_key = api_error(openai.AuthenticationError, 401)
        for step in ("invoke", "with_structured_output"):
            self.id = f"key-{step}"
            with patch.object(FakeModel, step, side_effect=bad_key) as call:
                with self.assertLogs("email_agent.worker", "ERROR"):
                    self.receive()
            self.assertEqual(call.call_count, 1)
            self.assertIn("AuthenticationError", self.email()["error"])
            service.retry(self.id)
            self.work()
            self.assertEqual(self.email()["status"], "waiting")

        self.id = "outage"
        reply = FakeModel().invoke("")
        errors = [openai.APITimeoutError(REQUEST), openai.APITimeoutError(REQUEST), reply]
        with patch.object(FakeModel, "invoke", side_effect=errors):
            self.receive()
        self.assertEqual(self.email()["status"], "waiting")

    def test_mail_server_down_while_reading_is_tried_again(self):
        with patch.object(mail, "read", side_effect=urllib.error.URLError("down")):
            with self.assertLogs("email_agent.worker", "ERROR"):
                self.receive()
        self.assertEqual(jobs.get(self.id)["state"], "queued")
        self.work()
        self.assertEqual(self.email()["status"], "waiting")

    def test_two_workers_handle_an_email_once(self):
        self.mailbox.add(self.id)
        jobs.add([self.id])
        entered, release = threading.Event(), threading.Event()

        def slow(_, prompt):
            entered.set()
            release.wait(10)
            return FakeModel.reply

        with patch.object(FakeModel, "invoke", slow):
            first = threading.Thread(target=worker.process, args=(self.graph, self.id))
            first.start()
            self.assertTrue(entered.wait(10))
            with patch.object(service, "advance") as advance:
                worker.process(self.graph, self.id)
            advance.assert_not_called()
            release.set()
            first.join(10)
        self.assertEqual(self.email()["status"], "waiting")

    def test_lock_is_freed_when_its_connection_dies(self):
        with store.lock("x") as mine, store.lock("x") as second:
            self.assertEqual((mine, second), (True, False))
        with store.connection() as conn:
            conn.execute("SELECT pg_advisory_lock(hashtextextended('y', 0))")
            conn.close()
        with store.lock("y") as mine:
            self.assertTrue(mine)


if __name__ == "__main__":
    unittest.main()
