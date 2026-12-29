"""LangGraph agent that triages customer support email."""

import os
import re
import uuid
from typing import Literal, TypedDict

from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from email_agent import mail
from email_agent.search import search, web_search

MODEL = "gpt-5.4-mini"

# Money language that always needs a person, whatever label the model chose
MONEY_PATTERN = re.compile(
    r"\$\s?\d|\b(refund\w*|reimburse\w*|money back|charged|billed|invoice\w*|chargeback)\b",
    re.IGNORECASE,
)

# Set to a chat model to override the default, for example in evaluation and tests
llm = None


class EmailClassification(TypedDict):
    intent: Literal["question", "bug", "billing", "feature", "complex"]
    urgency: Literal["low", "medium", "high", "critical"]
    topic: str
    summary: str


class EmailAgentState(TypedDict):
    email_content: str
    sender_email: str
    email_id: str
    classification: EmailClassification | None
    ticket_id: str | None
    search_results: list[str] | None
    used_web: bool | None
    customer_history: dict | None
    draft_response: str | None
    subject: str | None
    message_id: str | None
    status: Literal["sent", "rejected"] | None


def get_llm():
    """Return the configured chat model, creating it on first use."""
    return llm if llm is not None else ChatOpenAI(model=MODEL)


def auto_send_enabled() -> bool:
    """Report whether low-risk replies may be sent without review."""
    return os.getenv("AUTO_SEND", "").strip().lower() == "true"


def requires_review(classification: EmailClassification, email_content: str) -> bool:
    """Decide whether a person must approve the reply."""
    if not auto_send_enabled():
        return True
    return (
        classification.get("urgency") in ["high", "critical"]
        or classification.get("intent") in ["billing", "complex"]
        # Checked in code, because an email can talk the model into the wrong label
        or MONEY_PATTERN.search(email_content) is not None
    )


def classify_intent(state: EmailAgentState) -> dict:
    """Classify the email's intent, urgency and topic."""
    prompt = f"""
    Analyze this customer email and classify it:

    Email: {state['email_content']}
    From: {state['sender_email']}

    Provide classification, including intent, urgency, topic, and summary
    """
    structured_llm = get_llm().with_structured_output(EmailClassification)
    return {"classification": structured_llm.invoke(prompt)}


def search_documentation(state: EmailAgentState) -> dict:
    """Find knowledge base sections, plus web results when web search is configured."""
    classification = state["classification"]
    query = " ".join(
        [classification.get("topic", ""), classification.get("summary", ""), state["email_content"]]
    )
    # Only the topic goes to the web search provider, not the email itself
    web_results = web_search(classification.get("topic", ""))
    return {"search_results": search(query) + web_results, "used_web": bool(web_results)}


def bug_tracking(state: EmailAgentState) -> dict:
    """Open a ticket. The ID is generated locally; connect a real tracker here."""
    return {"ticket_id": f"BUG_{uuid.uuid4()}"}


def write_response(state: EmailAgentState) -> Command[Literal["human_review", "send_reply"]]:
    """Draft a reply, then route it to review or sending."""
    classification = state["classification"]
    context_sections = []

    if state.get("search_results"):
        formatted_docs = "\n".join(f"- {doc}" for doc in state["search_results"])
        context_sections.append(f"Relevant documentation:\n{formatted_docs}")

    if state.get("customer_history"):
        tier = state["customer_history"].get("tier", "standard")
        context_sections.append(f"Customer tier: {tier}")

    prompt = f"""
    Draft a response to this customer email:
    {state['email_content']}

    Email intent: {classification.get('intent', 'unknown')}
    Urgency level: {classification.get('urgency', 'medium')}

    {chr(10).join(context_sections)}

    Guidelines:
    - Be professional and helpful
    - Address their specific concern
    - Use the provided documentation when relevant
    - Be brief
    """
    response = get_llm().invoke(prompt)

    # Web pages are untrusted input, so a draft that used them always needs a person
    review = state.get("used_web") or requires_review(classification, state["email_content"])
    return Command(
        update={"draft_response": response.content},
        goto="human_review" if review else "send_reply",
    )


def human_review(state: EmailAgentState) -> Command[Literal["send_reply", "__end__"]]:
    """Pause until a person approves, edits or rejects the draft."""
    classification = state["classification"]

    # Code before interrupt() runs again on resume, so keep it free of side effects
    decision = interrupt(
        {
            "email_id": state["email_id"],
            "original_email": state["email_content"],
            "draft_response": state.get("draft_response", ""),
            "urgency": classification.get("urgency"),
            "intent": classification.get("intent"),
            "action": "Please review and approve/edit this response",
        }
    )

    # Only a real boolean approves, so a string such as "false" cannot send a reply
    if decision.get("approved") is True:
        edited = decision.get("edited_response", state["draft_response"])
        return Command(update={"draft_response": edited}, goto="send_reply")

    # Rejected: a person handles the email directly
    return Command(update={"status": "rejected"}, goto=END)


def send_reply(state: EmailAgentState) -> dict:
    """Mail the reply when a mail server is configured, otherwise print it."""
    if os.getenv("SMTP_HOST"):
        mail.send(
            mail.support_address(),
            state["sender_email"],
            f"Re: {state.get('subject') or 'your message'}",
            state["draft_response"],
            state.get("message_id") or "",
        )
    else:
        print(f"Sending reply to {state['sender_email']}:\n{state['draft_response']}")
    return {"status": "sent"}


def route_after_classify(state: EmailAgentState) -> list[str]:
    """Search for every email, and open a ticket only for bugs and complex issues."""
    if state["classification"]["intent"] in ["bug", "complex"]:
        return ["search_documentation", "bug_tracking"]
    return ["search_documentation"]


builder = StateGraph(EmailAgentState)
builder.add_node("classify_intent", classify_intent)
builder.add_node("search_documentation", search_documentation)
builder.add_node("bug_tracking", bug_tracking)
builder.add_node("write_response", write_response)
builder.add_node("human_review", human_review)
builder.add_node("send_reply", send_reply)

builder.add_edge(START, "classify_intent")
builder.add_conditional_edges(
    "classify_intent", route_after_classify, ["search_documentation", "bug_tracking"]
)
builder.add_edge("search_documentation", "write_response")
builder.add_edge("bug_tracking", "write_response")
builder.add_edge("send_reply", END)
