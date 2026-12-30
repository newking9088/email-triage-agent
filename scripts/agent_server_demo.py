"""Drive the workflow through LangGraph's Agent Server API.

Start the server in one terminal, then run this in another:
    uv run langgraph dev --no-browser
    uv run python scripts/agent_server_demo.py

The server saves threads and runs, which the app does for itself with Postgres. It prints replies
instead of mailing them, unless SMTP_HOST is set.
"""

import sys

import httpx
from langgraph_sdk import get_sync_client

URL = "http://127.0.0.1:2024"
GRAPH = "email-workflow"
EMAIL = {
    "email_id": "agent-server-demo",
    "sender_email": "customer@example.com",
    "email_content": "The export button does nothing when I click it.",
}


def main() -> None:
    """Create a thread, run to the review, approve, and list the saved steps."""
    client = get_sync_client(url=URL)
    try:
        thread_id = client.threads.create(metadata={"demo": "email-triage"})["thread_id"]
    except httpx.ConnectError:
        sys.exit("Agent Server is not running. Start it with: uv run langgraph dev --no-browser")
    print(f"1. Created thread {thread_id}")

    client.runs.wait(thread_id, GRAPH, input=EMAIL)
    state = client.threads.get_state(thread_id)
    question = state["interrupts"][0]["value"]
    print(f"2. Paused at {state['next'][0]} for {question['stage']} review")
    if question["stage"] != "draft":
        sys.exit("The email was flagged, so there is no draft to approve")
    print(f"   Draft: {question['draft_response'][:100]!r}")

    client.runs.wait(thread_id, GRAPH, command={"resume": {"approved": True}})
    print(f"3. Approved. Status: {client.threads.get_state(thread_id)['values']['status']}")

    print("4. Saved steps:")
    for item in reversed(client.threads.get_history(thread_id)):
        print(f"   {item['created_at'][11:19]}  next: {', '.join(item['next']) or 'end'}")


if __name__ == "__main__":
    main()
