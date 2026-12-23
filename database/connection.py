"""Connection and transaction policy. Every connection enforces foreign keys."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path


class DatabaseError(RuntimeError):
    """The database is missing, incompatible or cannot be used."""


def connect(path: str | Path, *, read_only: bool = False) -> sqlite3.Connection:
    """Open the database in autocommit mode. Use transaction() for writes.

    check_same_thread is off because a web server may create and close one
    request's connection on different worker threads. Never share a connection
    between concurrent callers.
    """
    path = Path(path).absolute()
    try:
        if read_only:
            if not path.is_file():
                raise DatabaseError("Database not found. Initialize and import it first.")
            conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=5,
                                   isolation_level=None, check_same_thread=False)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(path, timeout=5, isolation_level=None,
                                   check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
    except (OSError, sqlite3.Error) as exc:
        raise DatabaseError("Cannot open the database.") from exc
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection):
    """Commit the whole block or nothing."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
