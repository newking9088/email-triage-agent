"""Fetch mail and run the workflow. Start as many workers as you need."""

import logging
import os
import signal
import threading

from email_agent import jobs, mail, service
from email_agent.errors import is_temporary
from email_agent.store import lock

MAX_ATTEMPTS = 3

logger = logging.getLogger("email_agent.worker")


def _failed_step(graph, email_id: str) -> str:
    """Name the step that did not finish."""
    return ", ".join(graph.get_state(service.config(email_id)).next) or "reading the email"


def process(graph, email_id: str) -> None:
    """Move one email as far as it can go, unless another worker has it."""
    with lock(email_id) as mine:
        job = jobs.get(email_id) if mine else None
        if not job or job["state"] not in ("queued", "running"):
            return
        if job["attempts"] >= MAX_ATTEMPTS:
            step = _failed_step(graph, email_id)
            logger.warning("Email %s gave up after %s attempts at: %s", email_id, MAX_ATTEMPTS, step)
            jobs.fail(email_id, f"The run stopped {MAX_ATTEMPTS} times at: {step}")
            return
        jobs.start(email_id)
        try:
            state = service.advance(graph, email_id, job["decision"])
        except Exception as error:
            logger.exception("Email %s failed", email_id)
            started = bool(graph.get_state(service.config(email_id)).values)
            # Nothing has run yet, so a mail server hiccup only needs another look
            again = is_temporary(error) and not started
            reason = f"{type(error).__name__} at: {_failed_step(graph, email_id)}"
            jobs.fail(email_id, reason, "queued" if again else "failed")
        else:
            jobs.finish(email_id, state)


def run_once(graph) -> None:
    """Queue new mail, then process everything that is ready."""
    try:
        jobs.add(mail.inbound_ids())
    except OSError:
        logger.warning("Mail server is not reachable")  # saved work can still continue
    for email_id in jobs.ready():
        process(graph, email_id)


def main() -> None:
    """Work until asked to stop. The current email is finished first."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    interval = float(os.getenv("POLL_SECONDS", "3"))
    with service.open_graph(os.environ["DATABASE_URL"]) as graph:
        logger.info("Worker started")
        while not stop.is_set():
            try:
                run_once(graph)
            except Exception:
                logger.exception("Polling failed")
            stop.wait(interval)


if __name__ == "__main__":
    main()
