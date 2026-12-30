"""Send each reply once, even if the process stops in the middle.

A row is written before the send and updated after it. If a run finds a send that was started but
never finished, it looks for the message in the mailbox, and asks a person if it is not there.
"""

import hashlib

from email_agent import mail
from email_agent.errors import DeliveryUnknownError
from email_agent.store import connection


def message_id(email_id: str) -> str:
    """Return the same Message-ID for every attempt to answer one email."""
    domain = mail.support_address().split("@")[-1]
    return f"triage-{hashlib.sha256(email_id.encode()).hexdigest()[:32]}@{domain}"


def _get(email_id: str) -> dict | None:
    with connection() as conn:
        return conn.execute("SELECT * FROM sends WHERE email_id = %s", (email_id,)).fetchone()


def _start(email_id: str) -> None:
    query = """INSERT INTO sends (email_id, status) VALUES (%s, 'sending')
               ON CONFLICT (email_id) DO UPDATE
               SET status = 'sending', attempt = sends.attempt + 1, updated_at = now()"""
    with connection() as conn:
        conn.execute(query, (email_id,))


def _finish(email_id: str, status: str) -> None:
    query = "UPDATE sends SET status = %s, updated_at = now() WHERE email_id = %s"
    with connection() as conn:
        conn.execute(query, (status, email_id))


def deliver(email_id: str, send, ask) -> None:
    """Send a reply unless it already went out.

    `send` takes the Message-ID. `ask` pauses for a person and returns their decision.
    """
    record = _get(email_id)
    if record and record["status"] == "sent":
        return
    while record and record["status"] == "sending":
        if mail.was_sent(message_id(email_id)):
            _finish(email_id, "sent")
            return
        decision = ask(record["attempt"])
        if decision.get("attempt") != record["attempt"]:
            continue  # a saved answer about an earlier attempt, so ask about this one
        if decision.get("send_again") is not True:
            _finish(email_id, "sent")  # the person confirmed it arrived
            return
        break

    _start(email_id)
    try:
        send(message_id(email_id))
    except DeliveryUnknownError:
        raise  # the row stays at "sending", so the next try checks the mailbox
    except Exception:
        _finish(email_id, "not_sent")
        raise
    _finish(email_id, "sent")
