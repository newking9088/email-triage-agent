"""Send mail over SMTP and read the local Mailpit inbox."""

import json
import os
import smtplib
import urllib.parse
import urllib.request
from email.message import EmailMessage


def support_address() -> str:
    """Return the address customers write to."""
    return os.getenv("SUPPORT_ADDRESS", "support@example.com")


def send(sender: str, recipient: str, subject: str, body: str, in_reply_to: str = "") -> None:
    """Deliver one plain text message to the configured SMTP server."""
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    if in_reply_to:
        message["In-Reply-To"] = message["References"] = f"<{in_reply_to.strip('<>')}>"
    message.set_content(body)
    port = int(os.getenv("SMTP_PORT", "1025"))
    with smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=10) as server:
        server.send_message(message)


def _get(path: str) -> dict:
    base = os.getenv("MAILPIT_URL", "http://localhost:8025")
    with urllib.request.urlopen(f"{base}{path}", timeout=10) as response:
        return json.load(response)


def inbound_ids() -> list[str]:
    """Return the IDs of messages addressed to support, oldest first."""
    query = urllib.parse.urlencode({"query": f'to:"{support_address()}"', "limit": 200})
    return [message["ID"] for message in _get(f"/api/v1/search?{query}")["messages"]][::-1]


def read(message_id: str) -> dict:
    """Return one message as the fields the workflow needs."""
    message = _get(f"/api/v1/message/{urllib.parse.quote(message_id)}")
    return {
        "email_id": message_id,
        "sender_email": message["From"]["Address"],
        "reply_to": next((a["Address"] for a in message.get("ReplyTo") or []), None),
        "subject": message.get("Subject", ""),
        "body": message.get("Text", ""),
        "message_id": message.get("MessageID", ""),
    }
