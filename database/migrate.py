"""Forward-only, checksummed SQL migrations applied in one transaction."""

import sqlite3
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from .connection import DatabaseError, transaction

DIRECTORY = Path(__file__).resolve().parent / "migrations"


def _migrations():
    found = []
    for path in sorted(DIRECTORY.glob("[0-9][0-9][0-9][0-9]_*.sql")):
        sql = path.read_text(encoding="utf-8")
        found.append((int(path.name[:4]), path.stem, sha256(sql.encode()).hexdigest(), sql))
    if [row[0] for row in found] != list(range(1, len(found) + 1)):
        raise DatabaseError("Migration files must be numbered 0001, 0002, ... without gaps")
    return found


SCHEMA_VERSION = len(_migrations())


def _statements(sql):
    pending = ""
    for line in sql.splitlines(keepends=True):
        pending += line
        if sqlite3.complete_statement(pending):
            yield pending
            pending = ""
    if any(line.strip() and not line.strip().startswith("--") for line in pending.splitlines()):
        raise DatabaseError("Unterminated SQL statement in a migration")


def current_version(conn) -> int:
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'schema_migrations'").fetchone():
        return 0
    return conn.execute("SELECT coalesce(max(version), 0) FROM schema_migrations").fetchone()[0]


def migrate(conn) -> list[int]:
    """Apply pending migrations and return their versions. Safe to repeat."""
    applied = []
    try:
        with transaction(conn):
            conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations ("
                         "version INTEGER PRIMARY KEY, name TEXT NOT NULL, "
                         "checksum TEXT NOT NULL, applied_at TEXT NOT NULL)")
            rows = conn.execute("SELECT version, checksum FROM schema_migrations").fetchall()
            history = dict(rows)
            known = _migrations()
            if history and max(history) > len(known):
                raise DatabaseError("Database schema is newer than this MatchLens version")
            for version, name, checksum, sql in known:
                if version in history:
                    if history[version] != checksum:
                        raise DatabaseError(f"Applied migration {version} has changed")
                    continue
                for statement in _statements(sql):
                    conn.execute(statement)
                conn.execute("INSERT INTO schema_migrations VALUES (?, ?, ?, ?)",
                             (version, name, checksum, datetime.now(UTC).isoformat()))
                applied.append(version)
    except sqlite3.Error as exc:
        raise DatabaseError(f"Migration failed: {exc}") from exc
    return applied
