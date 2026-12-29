"""Operations on emails held in the checkpointer, shared by the CLI and the web app."""

from contextlib import contextmanager

from langgraph.types import Command

from email_agent.agent import builder
from email_agent.store import open_checkpointer


@contextmanager
def open_graph(location: str):
    """Compile the agent against a database."""
    with open_checkpointer(location) as checkpointer:
        yield builder.compile(checkpointer=checkpointer)


def config(email_id: str) -> dict:
    """Each email is its own thread."""
    return {"configurable": {"thread_id": email_id}}


def submit(graph, email_content: str, sender_email: str, email_id: str, **extra) -> dict:
    """Run a new email until it is sent or pauses for review."""
    if graph.get_state(config(email_id)).values:
        raise ValueError(f"Email {email_id!r} has already been submitted")
    state = {"email_content": email_content, "sender_email": sender_email, "email_id": email_id}
    return graph.invoke({**state, **extra}, config(email_id))


def is_unfinished(snapshot) -> bool:
    """Report whether a run stopped partway, for example because a request failed."""
    return bool(snapshot.next) and not snapshot.interrupts


def resume_unfinished(graph, email_id: str) -> None:
    """Continue a run from its last saved step."""
    graph.invoke(None, config(email_id))


def email_ids(graph) -> list[str]:
    """Return every saved email ID, most recently updated first."""
    saved = graph.checkpointer.list(None)
    return list(dict.fromkeys(item.config["configurable"]["thread_id"] for item in saved))


def pending(graph) -> list[dict]:
    """Return the review request of every email waiting for a person."""
    return [
        interrupt.value
        for email_id in email_ids(graph)
        for interrupt in graph.get_state(config(email_id)).interrupts
    ]


def decide(graph, email_id: str, approved: bool, edited_response: str | None = None) -> dict:
    """Resume a paused email with the reviewer's decision."""
    if not graph.get_state(config(email_id)).interrupts:
        raise ValueError(f"Email {email_id!r} is not waiting for review")
    decision: dict = {"approved": approved}
    if edited_response is not None:
        decision["edited_response"] = edited_response
    return graph.invoke(Command(resume=decision), config(email_id))
