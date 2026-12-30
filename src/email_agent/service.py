"""Run emails through the workflow, and queue what people decide about them."""

import logging
from contextlib import contextmanager

from langgraph.types import Command

from email_agent import jobs, mail, telemetry, tracing
from email_agent.agent import builder
from email_agent.store import open_database

logger = logging.getLogger(__name__)

MAX_CONTENT = 10_000
# Which status the review page shows for each kind of pause
WAITING_FOR = {"draft": "waiting", "security": "flagged", "delivery": "unconfirmed"}


class NotWaitingError(ValueError):
    """The email is not waiting for this decision."""


@contextmanager
def open_graph(url: str):
    """Compile the workflow against a database."""
    tracing.configure()
    telemetry.configure()
    with open_database(url) as checkpointer:
        yield builder.compile(checkpointer=checkpointer)


def config(email_id: str) -> dict:
    """Each email is its own thread."""
    return {"configurable": {"thread_id": email_id}}


def _question(snapshot) -> dict:
    """Return what a paused email is asking, or an empty dictionary."""
    return snapshot.interrupts[0].value if snapshot.interrupts else {}


def _stage(snapshot) -> str:
    return _question(snapshot).get("stage", "draft") if snapshot.interrupts else ""


def advance(graph, email_id: str, decision: dict | None = None) -> str:
    """Run an email until it ends or needs a person, and return the job state.

    Finished steps are never run again. The caller must hold the email's lock.
    """
    snapshot = graph.get_state(config(email_id))
    if not snapshot.values:
        message = mail.read(email_id)
        if message["sender_email"].lower() == mail.support_address().lower():
            return "skipped"  # never answer our own mail
        content = f"{message['subject']}\n\n{message.pop('body')}".strip()
        step = {**message, "email_content": content[:MAX_CONTENT]}
    elif snapshot.interrupts:
        if not decision or decision["stage"] != _stage(snapshot):
            return "paused"
        step = Command(resume=decision)
    elif snapshot.next:
        step = None  # continue from the last saved step
    else:
        return "done"
    with telemetry.workflow(email_id) as run:
        settings = {**config(email_id), **tracing.run_config(email_id)}
        # "sync" saves each step before the next one starts
        try:
            result = graph.invoke(step, settings, durability="sync")
        except Exception as error:
            # Logged inside the run, so that it carries the trace ID
            logger.error("Email %s run failed: %s", email_id, type(error).__name__)
            raise
        run.outcome = "paused" if "__interrupt__" in result else "done"
        logger.info("Email %s run ended: %s", email_id, run.outcome)
    return run.outcome


def _decide(graph, email_id: str, stage: str, **decision):
    """Queue a decision for the worker. A stale page must not approve an unseen draft."""
    snapshot = graph.get_state(config(email_id))
    if _stage(snapshot) == stage:
        attempt = _question(snapshot).get("attempt")
        if jobs.decide(email_id, {"stage": stage, "attempt": attempt, **decision}):
            return snapshot
    raise NotWaitingError(f"Email {email_id!r} is not waiting for {stage} review")


def decide(graph, email_id: str, approved: bool, edited_response: str | None = None) -> None:
    """Approve or reject a draft."""
    edit = {} if edited_response is None else {"edited_response": edited_response}
    snapshot = _decide(graph, email_id, "draft", approved=approved, **edit)
    if not approved:
        outcome = "rejected"
    elif edited_response in (None, snapshot.values.get("draft_response")):
        outcome = "approved"
    else:
        outcome = "edited"
    telemetry.review_decision("draft", outcome)
    logger.info("Email %s draft %s", email_id, outcome)
    tracing.record_decision(snapshot, "reviewer_decision", outcome, outcome == "approved")


def decide_security(graph, email_id: str, released: bool) -> None:
    """Release a flagged email for drafting, or end it without a reply."""
    snapshot = _decide(graph, email_id, "security", released=released)
    outcome = "released" if released else "dismissed"
    telemetry.review_decision("security", outcome)
    logger.info("Email %s security hold %s", email_id, outcome)
    tracing.record_decision(snapshot, "security_decision", outcome, not released)


def decide_delivery(graph, email_id: str, send_again: bool) -> None:
    """Send a reply again after an interrupted send, or confirm that it arrived."""
    _decide(graph, email_id, "delivery", send_again=send_again)


def retry(email_id: str) -> None:
    """Continue a failed email from its last saved step."""
    if not jobs.retry(email_id):
        raise NotWaitingError(f"Email {email_id!r} has not failed")


def _outcome(task) -> str:
    """Say how a step ended. The error text can hold private data, so only its type is shown."""
    if task.result is not None:
        return "finished after an error" if task.error else "finished"
    if task.error:
        return f"failed: {str(task.error).split('(')[0]}"
    return "waiting for a person" if task.interrupts else "not finished"


def history(graph, email_id: str) -> list[dict]:
    """List the steps an email went through, oldest first."""
    snapshots = list(graph.get_state_history(config(email_id)))[::-1]
    return [
        {"time": snapshot.created_at, "step": task.name, "outcome": _outcome(task)}
        for snapshot in snapshots
        for task in snapshot.tasks
        if not task.name.startswith("__")
    ]


def describe(graph, job: dict) -> dict:
    """Summarize one email for the review page."""
    snapshot = graph.get_state(config(job["email_id"]))
    values = snapshot.values
    classification = values.get("classification") or {}
    screening = values.get("screening") or {}
    status = {
        "paused": WAITING_FOR.get(_stage(snapshot), "processing"),
        "failed": "failed",
        "done": values.get("status") or "done",
    }.get(job["state"], "processing")
    return {
        "id": job["email_id"],
        "status": status,
        "updated": job["updated_at"].isoformat(),
        "error": job["error"],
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
