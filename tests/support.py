"""Shared fakes, and a fresh Postgres database for each test class."""

import os
import unittest
import uuid
from unittest.mock import patch

import psycopg

from email_agent import agent, mail, service, worker
from tests.test_agent import FakeModel

DATABASE = os.getenv("TEST_DATABASE_URL")


class Crash(BaseException):
    """Stands in for a killed process: normal error handling does not see it."""


class FakeMailbox:
    """Hold mail in memory, with switches for each way a send can go wrong."""

    def __init__(self):
        self.inbound = {}
        self.sent = []
        self.before_accept = None  # raised before the server takes the message
        self.after_accept = None  # raised after it did

    def add(self, email_id, body="Is this available in blue?", sender="customer@example.com"):
        self.inbound[email_id] = {
            "email_id": email_id,
            "sender_email": sender,
            "reply_to": None,
            "subject": "Color",
            "body": body,
            "message_id": "1@example.com",
        }

    def send(self, sender, recipient, subject, body, in_reply_to="", message_id=""):
        if self.before_accept:
            raise self.before_accept
        self.sent.append({"to": recipient, "body": body, "message_id": message_id})
        if self.after_accept:
            raise self.after_accept

    def was_sent(self, message_id):
        return any(message["message_id"] == message_id for message in self.sent)


@unittest.skipUnless(DATABASE, "set TEST_DATABASE_URL to run the Postgres tests")
class DatabaseTestCase(unittest.TestCase):
    """Run the real worker and storage with a fake model and mailbox."""

    @classmethod
    def setUpClass(cls):
        name = f"triage_test_{uuid.uuid4().hex[:12]}"
        with psycopg.connect(DATABASE, autocommit=True) as conn:
            conn.execute(f"CREATE DATABASE {name}")
        cls.addClassCleanup(cls._drop, name)
        cls.url = psycopg.conninfo.make_conninfo(DATABASE, dbname=name)

    @staticmethod
    def _drop(name):
        with psycopg.connect(DATABASE, autocommit=True) as conn:
            conn.execute(f"DROP DATABASE {name} WITH (FORCE)")

    def setUp(self):
        self.mailbox = FakeMailbox()
        environment = {"DATABASE_URL": self.url, "SMTP_HOST": "mail.test"}
        for patcher in (
            patch.dict(os.environ, environment),
            patch.object(agent, "llm", FakeModel()),
            patch.object(mail, "inbound_ids", lambda: list(self.mailbox.inbound)),
            patch.object(mail, "read", lambda email_id: dict(self.mailbox.inbound[email_id])),
            patch.object(mail, "send", self.mailbox.send),
            patch.object(mail, "was_sent", self.mailbox.was_sent),
            patch("langgraph.pregel._retry.time.sleep"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        for name in ("AUTO_SEND", "TAVILY_API_KEY", "LANGSMITH_TRACING"):
            os.environ.pop(name, None)
        self.graph = self.open()
        self.id = uuid.uuid4().hex

    def open(self):
        context = service.open_graph(self.url)
        graph = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        return graph

    def work(self):
        worker.run_once(self.graph)

    def receive(self, **options):
        """Deliver one email and let the worker handle it."""
        self.mailbox.add(self.id, **options)
        self.work()

    def email(self):
        from email_agent import jobs

        return service.describe(self.graph, jobs.get(self.id))
