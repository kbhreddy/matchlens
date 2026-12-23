import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from database import DatabaseError, connect, current_version, migrate, transaction
from database.migrate import SCHEMA_VERSION
from database.queries import APPEARANCES


class MigrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        # Non-ASCII and URI-special characters: read-only mode opens a file: URI.
        self.path = Path(temporary.name) / "match lens — #1?.db"

    def test_initialize_then_repeat(self):
        with closing(connect(self.path)) as conn:
            self.assertEqual(current_version(conn), 0)
            self.assertEqual(migrate(conn), list(range(1, SCHEMA_VERSION + 1)))
            self.assertEqual(migrate(conn), [])
            self.assertEqual(current_version(conn), SCHEMA_VERSION)

    def test_foreign_keys_are_enforced(self):
        with closing(connect(self.path)) as conn:
            migrate(conn)
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("INSERT INTO seasons(competition_id, source_ref, name) "
                             "VALUES (9, 'x', 'x')")

    def test_read_only_connection_cannot_write(self):
        with closing(connect(self.path)) as conn:
            migrate(conn)
        with closing(connect(self.path, read_only=True)) as conn:
            self.assertEqual(current_version(conn), SCHEMA_VERSION)
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("DELETE FROM sources")

    def test_read_only_open_of_missing_database_creates_nothing(self):
        with self.assertRaises(DatabaseError):
            connect(self.path, read_only=True)
        self.assertFalse(self.path.exists())

    def test_changed_or_newer_migration_history_is_refused(self):
        with closing(connect(self.path)) as conn:
            migrate(conn)
            conn.execute("UPDATE schema_migrations SET checksum = 'edited'")
            with self.assertRaisesRegex(DatabaseError, "changed"):
                migrate(conn)
            conn.execute("INSERT INTO schema_migrations VALUES (999, 'future', 'x', 'now')")
            with self.assertRaisesRegex(DatabaseError, "newer"):
                migrate(conn)

    def test_per_person_lookups_use_indexes(self):
        with closing(connect(self.path)) as conn:
            migrate(conn)
            for column in ("team_id", "player_id"):
                plan = [row["detail"] for row in conn.execute(
                    f"EXPLAIN QUERY PLAN SELECT match_id FROM {APPEARANCES} "
                    f"WHERE {column} = 1")]
                scans = [step for step in plan
                         if step.startswith("SCAN ") and "appearance" not in step]
                self.assertEqual(scans, [], (column, plan))

    def test_transaction_rolls_back_on_error(self):
        with closing(connect(self.path)) as conn:
            migrate(conn)
            with self.assertRaises(RuntimeError), transaction(conn):
                conn.execute("INSERT INTO sources(key, name, is_synthetic, attribution) "
                             "VALUES ('k', 'n', 0, 'a')")
                raise RuntimeError("stop")
            self.assertEqual(conn.execute("SELECT count(*) FROM sources").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
