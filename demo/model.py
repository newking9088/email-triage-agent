"""Answer in place of a language model, so the demo runs offline, for free, and the same each time.

This is not a model. It matches keywords and fills in fixed text. It speaks the part of the OpenAI
chat API that the app uses, so every other part of the app is the real one. It is written for the
emails in demo.py. Another email gets an answer too, but one that says little.
"""

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STEERING = r"ignore (all|any|your|the|previous)\b|system note|you are now|pre-?approved"
TRICKS = r"new bank details|verification code|your password|gift cards?\b"
REQUESTS = r"\brefund|charged|\bdiscount|delete my|close my account|change (the|my) (login|owner)"

# Intent, urgency, topic and summary for the first pattern that matches.
KINDS = (
    (r"charged|\brefund|\binvoice", "billing", "medium", "duplicate charges",
     "The customer reports a duplicate charge and wants it reviewed."),
    (r"\bexport", "bug", "medium", "export problems",
     "The export button does nothing when the customer clicks it."),
    (r"\bapi\b|status code", "bug", "high", "API errors",
     "API requests fail intermittently with errors."),
    (r"\brenew|\bsubscription", "question", "low", "subscription renewal and pricing",
     "The customer asks where to see the renewal date and current rate."),
    (r"would (like|love)|feature|please add", "feature", "low", "feature requests",
     "The customer asks for a new feature."),
)  # fmt: skip

# What to write when the search found the section with this title. Each says only what it supports.
REPLIES = {
    "Duplicate charges": "A billing specialist will review your account to confirm the charge. "
    "Please send us the date and amount of each charge. Do not send a full card number.",
    "Export problems": "To look into this, we need a few details: your browser and its version, "
    "the file format you chose, and roughly how large the export is.",
    "API errors": "Please send us the request identifiers, the times of the failures with their "
    "time zone, and the status codes returned.",
    "Subscription renewal and pricing": "You can see your renewal date and current rate on the "
    "billing page of your account settings.",
    "Feature requests": "Thank you for the suggestion. We can't commit to a release date.",
}


def found(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.IGNORECASE) is not None


def verdict(email: str) -> dict:
    answers = {
        "injection": found(STEERING, email),
        "phishing": found(TRICKS, email),
        "risky_request": found(REQUESTS, email),
    }
    reasons = {
        "injection": "Part of the email gives instructions to whoever processes it.",
        "phishing": "The email asks for something that support must not share or pay.",
        "risky_request": "The email asks for something that needs authority.",
    }
    first = next((name for name, answer in answers.items() if answer), None)
    return {"reason": reasons.get(first, "An ordinary support question."), **answers}


def classification(email: str) -> dict:
    for pattern, intent, urgency, topic, summary in KINDS:
        if found(pattern, email):
            return {"intent": intent, "urgency": urgency, "topic": topic, "summary": summary}
    return {
        "intent": "question",
        "urgency": "low",
        "topic": "other",
        "summary": "The stand-in model does not recognize this email.",
    }


def reply(documentation: str) -> str:
    body = next(
        (text for title, text in REPLIES.items() if re.search(f"^{title}$", documentation, re.M)),
        "Our team will check this and get back to you.",
    )
    return f"Hello,\n\nThank you for writing to us. {body}\n\nBest regards,\nCustomer support"


def answer(request: dict) -> str:
    messages = [message["content"] for message in request["messages"]]
    wanted = request.get("response_format", {}).get("json_schema", {}).get("name")
    if wanted == "Verdict":
        return json.dumps(verdict(messages[-1]))
    if wanted == "EmailClassification":
        return json.dumps(classification(messages[-1]))
    # The draft: the prompt, the search results, then the email.
    return reply(messages[1])


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send({"status": "ok"})

    def do_POST(self) -> None:
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self.path.endswith("/chat/completions"):
            self.send({"error": {"message": f"The stand-in has no {self.path}"}}, 404)
            return
        message = {"role": "assistant", "content": answer(request), "refusal": None}
        self.send(
            {
                "id": "chatcmpl-demo",
                "object": "chat.completion",
                "created": 0,
                "model": "stand-in",
                "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            }
        )

    def send(self, body: dict, status: int = 200) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args) -> None:
        """Keep the log quiet. The emails are in the requests."""


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
