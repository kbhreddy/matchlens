"""python -m database [--db PATH] init | import-demo | import-local | status"""

import argparse
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from loader import load_json

from .connection import DatabaseError, connect
from .importers import (
    DFL_FIXTURE,
    ImportDataError,
    import_dfl_match,
    import_statsbomb_match,
    import_synthetic_tracking,
)
from .migrate import current_version, migrate

ROOT = Path(__file__).resolve().parents[1]


def _setting(name, default):
    return Path(os.environ.get(name) or ROOT / default)


def _import_demo(conn):
    for folder, match_id in (("examples/demo", 1), ("examples/events-demo", 2)):
        outcome = import_statsbomb_match(conn, 2, 27, match_id, ROOT / folder)
        print(f"synthetic 2/27/{match_id}: {outcome}")
    print(f"synthetic tracking: {import_synthetic_tracking(conn, ROOT)}")
    return 0


def _local_matches(data_dir):
    """Yield (label, import function) for each match with local files."""
    for path in sorted(data_dir.glob("matches/*/*.json")):
        label = f"{path.parent.name}/{path.stem}"
        try:
            competition_id, season_id = int(path.parent.name), int(path.stem)
            listed = load_json(path)
            ids = [match["match_id"] for match in listed]
            ids = [i for i in ids if (data_dir / "events" / f"{int(i)}.json").is_file()]
        except (ValueError, KeyError, TypeError):
            yield f"statsbomb {label}", _unreadable_list
            continue
        for match_id in ids:
            yield (f"statsbomb {label}/{match_id}",
                   lambda conn, c=competition_id, s=season_id, m=match_id:
                   import_statsbomb_match(conn, c, s, m, data_dir))
    if any((data_dir / DFL_FIXTURE / name).is_file() for name in ("match.xml", "positions.xml")):
        yield "dfl-idsse J03WMX", lambda conn: import_dfl_match(conn, data_dir)


def _unreadable_list(conn):
    raise ImportDataError("Cannot read this match list")


def _import_local(conn, data_dir):
    found = failed = 0
    for label, run in _local_matches(data_dir):
        found += 1
        try:
            print(f"{label}: {run(conn)}", flush=True)
        except (ImportDataError, sqlite3.Error) as exc:
            failed += 1
            print(f"{label}: failed: {exc}", file=sys.stderr, flush=True)
    if not found:
        print("No local matches found. See data/SOURCE.md.", file=sys.stderr)
        return 1
    if failed:
        print(f"{failed} of {found} imports failed.", file=sys.stderr)
    return 1 if failed else 0


def _status(conn):
    print(f"schema version: {current_version(conn)}")
    tables = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                          "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    for (table,) in tables:
        quoted = table.replace('"', '""')
        print(f'{table}: {conn.execute(f"SELECT count(*) FROM \"{quoted}\"").fetchone()[0]}')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m database",
                                     description="Build the local MatchLens database.")
    parser.add_argument("--db", type=Path, help="database file (default: MATCHLENS_DB "
                        "or data/local/matchlens.db)")
    parser.add_argument("command", choices=("init", "import-demo", "import-local", "status"))
    args = parser.parse_args(argv)
    path = args.db or _setting("MATCHLENS_DB", "data/local/matchlens.db")
    try:
        with closing(connect(path, read_only=args.command == "status")) as conn:
            if args.command == "status":
                return _status(conn)
            applied = migrate(conn)
            if args.command == "init":
                print(f"schema version: {current_version(conn)} ({len(applied)} applied)")
                return 0
            if args.command == "import-demo":
                return _import_demo(conn)
            return _import_local(conn, _setting("MATCHLENS_DATA_DIR", "data/raw"))
    except (DatabaseError, ImportDataError, sqlite3.Error, OSError) as exc:
        # OSError text includes the full path; report only the reason.
        reason = exc.strerror if isinstance(exc, OSError) else exc
        print(f"Error: {reason}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
