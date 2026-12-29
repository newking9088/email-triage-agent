"""LangSmith tracing: mask personal data, label each run and record review decisions."""

import logging
import threading
from importlib.metadata import version

import langsmith
from langsmith import Client, uuid7
from langsmith.anonymizer import create_anonymizer
from langsmith.utils import get_tracer_project, tracing_is_enabled

from email_agent import agent

logger = logging.getLogger(__name__)

# Patterns catch common formats only. Names and free-form details still get through.
MASKS = [
    {"pattern": r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "replace": "[email]"},
    {"pattern": r"(?<![\w-])(?:\d[ -]?){12,18}\d(?![\w-])", "replace": "[card]"},
    {"pattern": r"(?<![\w-])\d{3}-\d{2}-\d{4}(?![\w-])", "replace": "[ssn]"},
    {
        "pattern": r"(?<![\w-])(?:\+\d{1,3}[ .-]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?![\w-])",
        "replace": "[phone]",
    },
]

mask = create_anonymizer(MASKS)


def configure() -> None:
    """Send every trace from this process through a client that masks it first."""
    if tracing_is_enabled():
        langsmith.configure(client=Client(anonymizer=mask))


def run_config(email_id: str) -> dict:
    """Label a run. LangGraph saves the metadata with each checkpoint too."""
    run_id = uuid7()
    return {
        "run_id": run_id,
        "metadata": {
            "email_id": email_id,
            "model": getattr(agent.llm, "model_name", agent.MODEL),
            "app_version": version("email-triage-agent"),
            "trace_run_id": str(run_id),
        },
    }


def _send_feedback(run_id: str, decision: str) -> None:
    try:
        client = langsmith.run_trees.get_cached_client()
        project = client.read_project(project_name=get_tracer_project())
        client.create_feedback(
            run_id=run_id,
            key="reviewer_decision",
            score=decision == "approved",
            value=decision,
            session_id=project.id,
            extend_trace_retention=False,
            stop_after_attempt=3,
        )
    except Exception:
        logger.warning("Could not record the review decision in LangSmith", exc_info=True)


def record_decision(snapshot, approved: bool, edited_response: str | None) -> None:
    """Attach the reviewer's choice to the trace that wrote the draft, without waiting."""
    run_id = (snapshot.metadata or {}).get("trace_run_id")
    if not run_id or not tracing_is_enabled():
        return
    if not approved:
        decision = "rejected"
    elif edited_response in (None, snapshot.values.get("draft_response")):
        decision = "approved"
    else:
        decision = "edited"
    threading.Thread(target=_send_feedback, args=(run_id, decision)).start()
