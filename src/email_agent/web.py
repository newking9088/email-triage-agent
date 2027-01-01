"""Review API and page. Decisions are saved for the worker to carry out."""

import os
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from email_agent import jobs, mail, service
from email_agent.errors import DeliveryUnknownError

PAGE = Path(__file__).parent / "static" / "index.html"

QUEUED = {"status": "queued"}


class NewEmail(BaseModel):
    sender: str = Field(pattern=r"^[^@\s]+@[^@\s]+$", max_length=200)
    subject: str = Field(pattern=r"^[^\r\n]*$", max_length=200)
    body: str = Field(min_length=1, max_length=5_000)


class Approval(BaseModel):
    response: str | None = Field(default=None, min_length=1, max_length=10_000)


class NoDetails(BaseModel):
    pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the database while the app is up. The worker runs the workflow, not this process."""
    with service.open_graph(os.environ["DATABASE_URL"]) as graph:
        app.state.graph = graph
        yield


app = FastAPI(title="Email Triage", lifespan=lifespan)
# There is no login yet, so refuse requests addressed to any other host name
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.get("/", include_in_schema=False)
def page() -> HTMLResponse:
    """Serve the review page, with a link to the mailbox."""
    html = PAGE.read_text(encoding="utf-8")
    mailbox = os.getenv("MAILBOX_PAGE", "http://localhost:8025")
    return HTMLResponse(html.replace("MAILBOX_PAGE", escape(mailbox)))


@app.get("/health")
def health() -> dict:
    """Report that the process is running."""
    return {"status": "ok"}


@app.get("/api/emails")
def list_emails(request: Request) -> list[dict]:
    """List recent emails and where they stand."""
    return [service.describe(request.app.state.graph, job) for job in jobs.recent()]


@app.get("/api/emails/{email_id}/history")
def email_history(email_id: str, request: Request) -> list[dict]:
    """List the steps an email went through."""
    if not jobs.get(email_id):
        raise HTTPException(404, "There is no such email")
    return service.history(request.app.state.graph, email_id)


@app.post("/api/emails", status_code=202)
def send_test_email(email: NewEmail) -> dict:
    """Mail a test message to support, as a customer would."""
    try:
        mail.send(email.sender, mail.support_address(), email.subject, email.body)
    except (OSError, DeliveryUnknownError) as error:
        raise HTTPException(502, "Could not reach the mail server") from error
    return {"status": "sent"}


@app.exception_handler(service.NotWaitingError)
def not_waiting(request: Request, error: service.NotWaitingError) -> JSONResponse:
    """Refuse a decision made on a stale page."""
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.post("/api/emails/{email_id}/approve", status_code=202)
def approve(email_id: str, approval: Approval, request: Request) -> dict:
    """Queue the draft, or the reviewer's replacement, for sending."""
    service.decide(request.app.state.graph, email_id, True, approval.response)
    return QUEUED


@app.post("/api/emails/{email_id}/reject", status_code=202)
def reject(email_id: str, body: NoDetails, request: Request) -> dict:
    """Discard the draft."""
    service.decide(request.app.state.graph, email_id, False)
    return QUEUED


@app.post("/api/emails/{email_id}/release", status_code=202)
def release(email_id: str, body: NoDetails, request: Request) -> dict:
    """Let a flagged email continue. Its reply still needs approval."""
    service.decide_security(request.app.state.graph, email_id, True)
    return QUEUED


@app.post("/api/emails/{email_id}/dismiss", status_code=202)
def dismiss(email_id: str, body: NoDetails, request: Request) -> dict:
    """End a flagged email without a reply."""
    service.decide_security(request.app.state.graph, email_id, False)
    return QUEUED


@app.post("/api/emails/{email_id}/send-again", status_code=202)
def send_again(email_id: str, body: NoDetails, request: Request) -> dict:
    """Repeat a send that was interrupted and did not arrive."""
    service.decide_delivery(request.app.state.graph, email_id, True)
    return QUEUED


@app.post("/api/emails/{email_id}/confirm-sent", status_code=202)
def confirm_sent(email_id: str, body: NoDetails, request: Request) -> dict:
    """Close an email whose interrupted send did arrive."""
    service.decide_delivery(request.app.state.graph, email_id, False)
    return QUEUED


@app.post("/api/emails/{email_id}/retry", status_code=202)
def retry(email_id: str, body: NoDetails) -> dict:
    """Continue a failed email from its last saved step."""
    service.retry(email_id)
    return QUEUED
