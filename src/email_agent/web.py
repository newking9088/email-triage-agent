"""Review API and page, with a background poller for incoming mail."""

import logging
import os
import smtplib
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from email_agent import mail, service
from email_agent.inbox import Inbox

PAGE = Path(__file__).parent / "static" / "index.html"

logger = logging.getLogger(__name__)


class NewEmail(BaseModel):
    sender: str = Field(pattern=r"^[^@\s]+@[^@\s]+$", max_length=200)
    subject: str = Field(pattern=r"^[^\r\n]*$", max_length=200)
    body: str = Field(min_length=1, max_length=5_000)


class Approval(BaseModel):
    response: str | None = Field(default=None, min_length=1, max_length=10_000)


class NoDetails(BaseModel):
    pass


def _poll_forever(inbox: Inbox, stop: threading.Event) -> None:
    interval = float(os.getenv("POLL_SECONDS", "3"))
    while not stop.wait(interval):
        try:
            inbox.poll()
        except OSError:
            logger.warning("Mail server is not reachable yet")
        except Exception:
            logger.exception("Polling failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the database and run the poller while the app is up."""
    location = os.getenv("DATABASE_URL") or os.getenv("EMAIL_AGENT_DB", "checkpoints.sqlite")
    with service.open_graph(location) as graph:
        app.state.inbox = Inbox(graph)
        stop = threading.Event()
        poller = threading.Thread(target=_poll_forever, args=(app.state.inbox, stop), daemon=True)
        poller.start()
        yield
        stop.set()
        poller.join(timeout=30)


app = FastAPI(title="Email Triage", lifespan=lifespan)
# There is no login yet, so refuse requests addressed to any other host name
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.get("/", include_in_schema=False)
def page() -> FileResponse:
    """Serve the review page."""
    return FileResponse(PAGE)


@app.get("/health")
def health() -> dict:
    """Report that the process is running."""
    return {"status": "ok"}


@app.get("/api/emails")
def list_emails(request: Request) -> list[dict]:
    """List every email and where it stands."""
    return request.app.state.inbox.all()


@app.post("/api/emails", status_code=202)
def send_test_email(email: NewEmail) -> dict:
    """Mail a test message to support, as a customer would."""
    try:
        mail.send(email.sender, mail.support_address(), email.subject, email.body)
    except (OSError, smtplib.SMTPException) as error:
        raise HTTPException(502, "Could not reach the mail server") from error
    return {"status": "sent"}


def _decide(request: Request, email_id: str, approved: bool, response: str | None) -> dict:
    inbox = request.app.state.inbox
    try:
        inbox.decide(email_id, approved, response)
    except service.NotWaitingError as error:
        raise HTTPException(409, str(error)) from error
    except (OSError, smtplib.SMTPException) as error:
        raise HTTPException(502, "Approved, but sending failed. It will be retried.") from error
    return inbox.describe(email_id)


@app.post("/api/emails/{email_id}/approve")
def approve(email_id: str, approval: Approval, request: Request) -> dict:
    """Send the draft, or the reviewer's replacement."""
    return _decide(request, email_id, True, approval.response)


@app.post("/api/emails/{email_id}/reject")
def reject(email_id: str, body: NoDetails, request: Request) -> dict:
    """Discard the draft."""
    return _decide(request, email_id, False, None)


def _decide_security(request: Request, email_id: str, released: bool) -> dict:
    inbox = request.app.state.inbox
    try:
        inbox.decide_security(email_id, released)
    except service.NotWaitingError as error:
        raise HTTPException(409, str(error)) from error
    except Exception as error:
        logger.exception("Could not finish email %s", email_id)
        raise HTTPException(502, "Released, but drafting failed. It will be retried.") from error
    return inbox.describe(email_id)


@app.post("/api/emails/{email_id}/release")
def release(email_id: str, body: NoDetails, request: Request) -> dict:
    """Let a flagged email continue. Its reply still needs approval."""
    return _decide_security(request, email_id, True)


@app.post("/api/emails/{email_id}/dismiss")
def dismiss(email_id: str, body: NoDetails, request: Request) -> dict:
    """End a flagged email without a reply."""
    return _decide_security(request, email_id, False)
