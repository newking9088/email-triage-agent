"""Run a saved email again from one of its steps, without sending anything.

    docker compose run --rm --build worker python -m email_agent.replay EMAIL_ID --from write_response

The state saved before that step is copied to a new thread, so the original does not change. Use it
to see what a new prompt or model does with a real case.
"""

import argparse
import os
import uuid

from langchain_openai import ChatOpenAI

from email_agent import agent, service, telemetry, tracing

STEPS = ("screen_email", "classify_intent", "search_documentation", "write_response")


def replay(graph, email_id: str, step: str) -> tuple[dict, dict, str]:
    """Return the original values, the new values and the new thread's ID."""
    source = service.config(email_id)
    original = graph.get_state(source).values
    if not original:
        raise ValueError(f"There is no saved email {email_id!r}")
    before = next((item for item in graph.get_state_history(source) if step in item.next), None)
    if before is None:
        raise ValueError(f"Email {email_id!r} never reached {step}")

    saved = graph.checkpointer.get_tuple(before.config)
    thread_id = f"replay-{uuid.uuid4().hex[:12]}"
    graph.checkpointer.put(
        {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}},
        saved.checkpoint,
        saved.metadata,
        saved.checkpoint["channel_versions"],
    )
    with telemetry.workflow(thread_id):
        settings = {**service.config(thread_id), **tracing.run_config(thread_id)}
        settings["metadata"]["replay_of"] = email_id
        # Reviews pause as usual, and this stops a reply that would have skipped review
        graph.invoke(None, settings, interrupt_before=["send_reply"], durability="sync")
    return original, graph.get_state(service.config(thread_id)).values, thread_id


def summarize(values: dict) -> dict:
    """Pick the parts worth comparing."""
    screening = values.get("screening") or {}
    classification = values.get("classification") or {}
    return {
        "risk": screening.get("risk"),
        "intent": classification.get("intent"),
        "urgency": classification.get("urgency"),
        "sections": [text.splitlines()[0] for text in values.get("search_results") or []],
        "draft": values.get("draft_response"),
    }


def main() -> None:
    """Replay one email and print what changed."""
    parser = argparse.ArgumentParser(description="Run a saved email again without sending.")
    parser.add_argument("email_id")
    parser.add_argument("--from", dest="step", choices=STEPS, default="write_response")
    parser.add_argument("--model", help="try another OpenAI chat model")
    args = parser.parse_args()

    os.environ.pop("SMTP_HOST", None)  # a second guard against sending
    if args.model:
        agent.llm = ChatOpenAI(model=args.model, timeout=30, max_retries=0)
    with service.open_graph(os.environ["DATABASE_URL"]) as graph:
        try:
            original, new, thread_id = replay(graph, args.email_id, args.step)
        except ValueError as error:
            parser.error(str(error))
    before, after = summarize(original), summarize(new)
    for key, value in before.items():
        if value == after[key]:
            print(f"{key}: unchanged")
        else:
            print(f"{key}:\n  original: {value}\n  replay:   {after[key]}")
    print(f"\nNothing was sent. The replay is saved as thread {thread_id}.")


if __name__ == "__main__":
    main()
