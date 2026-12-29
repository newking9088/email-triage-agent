"""Choose where paused emails are saved."""

from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


@contextmanager
def open_checkpointer(location: str):
    """Open Postgres for a postgresql:// URL, otherwise a SQLite file."""
    if not location.startswith(("postgresql://", "postgres://")):
        with SqliteSaver.from_conn_string(location) as checkpointer:
            yield checkpointer
        return
    options = {"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}
    with ConnectionPool(location, kwargs=options) as pool:
        checkpointer = PostgresSaver(pool)
        checkpointer.setup()
        yield checkpointer
