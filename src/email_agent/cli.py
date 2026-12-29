"""Command line interface with a SQLite checkpointer, so paused emails survive restarts."""

import argparse
import os
import uuid
from contextlib import contextmanager

from dotenv import find_dotenv, load_dotenv
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from email_agent.agent import builder

DEFAULT_DATABASE = "checkpoints.sqlite"


@contextmanager
def open_graph(database: str):
    """Compile the agent against a SQLite database."""
    with SqliteSaver.from_conn_string(database) as checkpointer:
        yield builder.compile(checkpointer=checkpointer)


def _config(email_id: str) -> dict:
    return {"configurable": {"thread_id": email_id}}


def submit(graph, email_content: str, sender_email: str, email_id: str) -> dict:
    """Run a new email until it is sent or pauses for review."""
    if graph.get_state(_config(email_id)).values:
        raise ValueError(f"Email {email_id!r} has already been submitted")
    state = {"email_content": email_content, "sender_email": sender_email, "email_id": email_id}
    return graph.invoke(state, _config(email_id))


def pending(graph) -> list[dict]:
    """Return the review request of every email waiting for a person."""
    saved = graph.checkpointer.list(None)
    email_ids = dict.fromkeys(item.config["configurable"]["thread_id"] for item in saved)
    return [
        interrupt.value
        for email_id in email_ids
        for interrupt in graph.get_state(_config(email_id)).interrupts
    ]


def decide(graph, email_id: str, approved: bool, edited_response: str | None = None) -> dict:
    """Resume a paused email with the reviewer's decision."""
    if not graph.get_state(_config(email_id)).interrupts:
        raise ValueError(f"Email {email_id!r} is not waiting for review")
    decision: dict = {"approved": approved}
    if edited_response is not None:
        decision["edited_response"] = edited_response
    return graph.invoke(Command(resume=decision), _config(email_id))


def build_parser() -> argparse.ArgumentParser:
    """Define the commands."""
    parser = argparse.ArgumentParser(prog="email-agent", description=__doc__)
    parser.add_argument("--db", default=None, help=f"default: {DEFAULT_DATABASE}")
    commands = parser.add_subparsers(dest="command", required=True)

    new = commands.add_parser("submit", help="process a new email")
    new.add_argument("text")
    new.add_argument("--sender", required=True)
    new.add_argument("--id", default=None)

    commands.add_parser("pending", help="list emails waiting for review")

    approve = commands.add_parser("approve", help="send a drafted reply")
    approve.add_argument("email_id")
    approve.add_argument("--response", help="replace the draft with this text")

    reject = commands.add_parser("reject", help="discard a draft and handle the email yourself")
    reject.add_argument("email_id")
    return parser


def main(argv: list[str] | None = None) -> None:
    """Run one command."""
    load_dotenv(find_dotenv(usecwd=True))
    parser = build_parser()
    args = parser.parse_args(argv)
    database = args.db or os.getenv("EMAIL_AGENT_DB", DEFAULT_DATABASE)

    with open_graph(database) as graph:
        try:
            if args.command == "submit":
                email_id = args.id or uuid.uuid4().hex[:8]
                result = submit(graph, args.text, args.sender, email_id)
                if "__interrupt__" in result:
                    print(f"{email_id} is waiting for review.\n\n{result['draft_response']}")
            elif args.command == "pending":
                for request in pending(graph):
                    print(
                        f"{request['email_id']}  {request['intent']}/{request['urgency']}\n"
                        f"Email: {request['original_email']}\n"
                        f"Draft: {request['draft_response']}\n"
                    )
            else:
                approved = args.command == "approve"
                decide(graph, args.email_id, approved, getattr(args, "response", None))
                print(f"{args.email_id} {'approved' if approved else 'rejected'}.")
        except ValueError as error:
            parser.error(str(error))


if __name__ == "__main__":
    main()
