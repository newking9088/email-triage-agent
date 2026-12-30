"""Turn incoming mail into workflow runs and report where each one stands."""

import logging
import threading
from collections import Counter, defaultdict

from email_agent import mail, service

MAX_ATTEMPTS = 3
MAX_CONTENT = 10_000

logger = logging.getLogger(__name__)


class Inbox:
    """Serialize work per email so a double click or the poller cannot send twice."""

    def __init__(self, graph):
        """Wrap a compiled graph that has a checkpointer."""
        self.graph = graph
        self.attempts: Counter = Counter()
        self._locks: defaultdict = defaultdict(threading.Lock)

    def process(self, email_id: str) -> None:
        """Start a new email, or finish one that stopped partway. Otherwise do nothing."""
        with self._locks[email_id]:
            snapshot = self.graph.get_state(service.config(email_id))
            unfinished = service.is_unfinished(snapshot)
            if (snapshot.values and not unfinished) or self.attempts[email_id] >= MAX_ATTEMPTS:
                return
            self.attempts[email_id] += 1
            if unfinished:
                service.resume_unfinished(self.graph, email_id)
                return
            message = mail.read(email_id)
            if message["sender_email"].lower() == mail.support_address().lower():
                return  # never answer our own mail
            content = f"{message['subject']}\n\n{message['body']}".strip()
            service.submit(
                self.graph,
                content[:MAX_CONTENT],
                message["sender_email"],
                email_id,
                subject=message["subject"],
                message_id=message["message_id"],
                reply_to=message["reply_to"],
            )

    def poll(self) -> None:
        """Process everything in the mailbox. One failure does not stop the rest."""
        for email_id in mail.inbound_ids():
            try:
                self.process(email_id)
            except Exception:
                logger.exception("Could not process email %s", email_id)

    def decide(self, email_id: str, approved: bool, response: str | None = None) -> None:
        """Apply a reviewer's decision."""
        with self._locks[email_id]:
            service.decide(self.graph, email_id, approved, response)

    def decide_security(self, email_id: str, released: bool) -> None:
        """Release a flagged email for drafting, or end it."""
        with self._locks[email_id]:
            service.decide_security(self.graph, email_id, released)

    def describe(self, email_id: str) -> dict:
        """Summarize one email for the review page."""
        snapshot = self.graph.get_state(service.config(email_id))
        values = snapshot.values
        classification = values.get("classification") or {}
        screening = values.get("screening") or {}
        if snapshot.interrupts:
            stage = snapshot.interrupts[0].value.get("stage")
            status = "flagged" if stage == "security" else "waiting"
        elif snapshot.next:
            status = "failed" if self.attempts[email_id] >= MAX_ATTEMPTS else "processing"
        else:
            status = values.get("status") or "skipped"
        return {
            "id": email_id,
            "status": status,
            "sender": values.get("sender_email", ""),
            "content": values.get("email_content", ""),
            "risk": screening.get("risk"),
            "reason": screening.get("reason"),
            "intent": classification.get("intent"),
            "urgency": classification.get("urgency"),
            "draft": values.get("draft_response"),
            "ticket_id": values.get("ticket_id"),
            "documentation": values.get("search_results") or [],
        }

    def all(self) -> list[dict]:
        """Summarize every email."""
        return [self.describe(email_id) for email_id in service.email_ids(self.graph)]
