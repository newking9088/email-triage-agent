"""One row per email: where it stands, and what a person decided.

queued -> running -> paused (waiting for a person), done, skipped or failed
"""

from psycopg.types.json import Jsonb

from email_agent.store import connection


def add(email_ids: list[str]) -> None:
    """Queue emails that have not been seen before."""
    query = "INSERT INTO jobs (email_id) SELECT unnest(%s::text[]) ON CONFLICT DO NOTHING"
    with connection() as conn:
        conn.execute(query, (email_ids,))


def ready() -> list[str]:
    """Return emails to work on. A running one is here too, in case its worker died."""
    query = "SELECT email_id FROM jobs WHERE state IN ('queued', 'running') ORDER BY created_at"
    with connection() as conn:
        return [row["email_id"] for row in conn.execute(query)]


def get(email_id: str) -> dict | None:
    """Return one job."""
    with connection() as conn:
        return conn.execute("SELECT * FROM jobs WHERE email_id = %s", (email_id,)).fetchone()


def recent(limit: int = 100) -> list[dict]:
    """Return the newest jobs, without skipped mail."""
    query = "SELECT * FROM jobs WHERE state <> 'skipped' ORDER BY created_at DESC LIMIT %s"
    with connection() as conn:
        return conn.execute(query, (limit,)).fetchall()


def start(email_id: str) -> None:
    """Count an attempt before doing any work, so that crashes are counted too."""
    query = """UPDATE jobs SET state = 'running', attempts = attempts + 1, updated_at = now()
               WHERE email_id = %s"""
    with connection() as conn:
        conn.execute(query, (email_id,))


def finish(email_id: str, state: str) -> None:
    """Record that the run stopped where it should."""
    query = """UPDATE jobs SET state = %s, attempts = 0, error = NULL, decision = NULL,
               updated_at = now() WHERE email_id = %s"""
    with connection() as conn:
        conn.execute(query, (state, email_id))


def fail(email_id: str, error: str, state: str = "failed") -> None:
    """Record an error. The decision stays, so a retry can still apply it."""
    query = "UPDATE jobs SET state = %s, error = %s, updated_at = now() WHERE email_id = %s"
    with connection() as conn:
        conn.execute(query, (state, error, email_id))


def decide(email_id: str, decision: dict) -> bool:
    """Queue a person's decision. Only the first one for a paused email counts."""
    query = """UPDATE jobs SET state = 'queued', decision = %s, updated_at = now()
               WHERE email_id = %s AND state = 'paused'"""
    with connection() as conn:
        return conn.execute(query, (Jsonb(decision), email_id)).rowcount == 1


def retry(email_id: str) -> bool:
    """Queue a failed email again. It continues from its last saved step."""
    query = """UPDATE jobs SET state = 'queued', attempts = 0, updated_at = now()
               WHERE email_id = %s AND state = 'failed'"""
    with connection() as conn:
        return conn.execute(query, (email_id,)).rowcount == 1
