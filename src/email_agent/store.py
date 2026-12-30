"""Postgres: checkpoints, jobs and send records in one database."""

import time
from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

TABLES = """
CREATE TABLE IF NOT EXISTS jobs (
    email_id   text PRIMARY KEY,
    state      text NOT NULL DEFAULT 'queued',
    attempts   integer NOT NULL DEFAULT 0,
    error      text,
    decision   jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sends (
    email_id   text PRIMARY KEY,
    status     text NOT NULL,
    attempt    integer NOT NULL DEFAULT 1,
    updated_at timestamptz NOT NULL DEFAULT now()
);
"""

_pool: ConnectionPool | None = None


def connection():
    """Borrow a connection. Each statement commits on its own."""
    if _pool is None:
        raise RuntimeError("The database is not open")
    return _pool.connection()


@contextmanager
def lock(name: str):
    """Yield whether this process got the lock. Postgres frees it if the process dies."""
    with connection() as conn:
        query = "SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS mine"
        mine = conn.execute(query, (name,)).fetchone()["mine"]
        try:
            yield mine
        finally:
            if mine:
                conn.execute("SELECT pg_advisory_unlock(hashtextextended(%s, 0))", (name,))


def _create_tables(checkpointer: PostgresSaver) -> None:
    """Create the tables once, even when the web app and the workers start together."""
    # Poll for the lock. A blocked wait would hold up the index builds that setup() runs.
    while True:
        with lock("setup") as mine:
            if mine:
                checkpointer.setup()
                with connection() as conn:
                    conn.execute(TABLES, prepare=False)
                return
        time.sleep(0.2)


@contextmanager
def open_database(url: str):
    """Connect, create missing tables and yield a checkpointer."""
    global _pool
    options = {"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}
    with ConnectionPool(url, kwargs=options, max_size=10) as pool:
        _pool = pool
        try:
            checkpointer = PostgresSaver(pool)
            _create_tables(checkpointer)
            yield checkpointer
        finally:
            _pool = None
