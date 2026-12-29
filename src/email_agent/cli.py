"""Command line interface. Paused emails are saved, so they survive restarts."""

import argparse
import os
import uuid

from dotenv import find_dotenv, load_dotenv

from email_agent.service import decide, open_graph, pending, submit

DEFAULT_DATABASE = "checkpoints.sqlite"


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
    database = (
        args.db or os.getenv("DATABASE_URL") or os.getenv("EMAIL_AGENT_DB", DEFAULT_DATABASE)
    )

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
