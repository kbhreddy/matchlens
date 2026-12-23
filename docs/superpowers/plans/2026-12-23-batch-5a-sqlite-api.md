# Batch 5A: SQLite and FastAPI foundation

**Goal:** A local, read-only, versioned API over a repeatable SQLite import of the
existing validated analysis, with tracking served from the original files.

**Architecture:** `database/` (standard library only) writes and reads SQLite.
`api/` (FastAPI) reads it. Importers call the existing analysis modules and store
their decisions; no football rule is re-implemented. Tracking frames stay in
their source files and are read through the existing adapters.

**Spec:** the Batch 5A brief (chat, 2026-12-23). Approval covers 5A only.

## Global constraints

- Python 3.13. `database/` imports no third-party package.
- Big Five leagues or clearly labelled synthetic data only. Metrica is never imported.
- NULL/`null` means unknown. Never report an unrecorded value as zero.
- No absolute paths, raw data or database files in Git, API responses or errors.
- Existing modules, CLI, JSON contracts, Studio and `replay_payload` stay unchanged.
- Parameterized SQL only. The API opens the database read-only.
- PostgreSQL-compatible SQL where practical (see `0001_initial.sql` header).

## Done by the lead (the contract)

`database/connection.py` (`connect`, `transaction`, `DatabaseError`),
`database/migrate.py` (`migrate`, `current_version`, `SCHEMA_VERSION`),
`database/migrations/0001_initial.sql`, `tests/test_migrations.py`.

## Task A: importers and CLI (database engineer)

Files: `database/importers.py` (split into a package only if it grows too large),
`database/__main__.py`, `tests/test_importers.py`.

- `import_statsbomb_match(conn, competition_id, season_id, match_id, data_dir) -> str`
- `import_dfl_match(conn, data_dir) -> str`
- `import_synthetic_tracking(conn, root) -> str`
- Each returns `"inserted"`, `"updated"` or `"unchanged"`, atomically.
- `python -m database [--db PATH] init | import-demo | import-local | status`

## Task B: queries and API (API engineer)

Files: `database/queries.py`, `api/`, `tests/api_fixture.py`, `tests/test_api.py`.

- `api.app.create_app(settings: api.settings.Settings) -> FastAPI`
- `api.settings.Settings(db_path, data_dir, project_root)` and `Settings.from_env()`
  (`MATCHLENS_DB` default `data/local/matchlens.db`, `MATCHLENS_DATA_DIR` default `data/raw`)
- `python -m api [--port N]` binds 127.0.0.1 only.
- `/api/v1`: health, competitions, seasons, matches, matches/{id}, .../stats,
  .../events, .../lineups, .../tracking, teams, teams/{id}, players, players/{id}

## Task C: integration (lead)

`tests/test_reconciliation.py` (importer to API against the Python analysis),
local five-fixture and DFL checks, CI, performance, documentation.

## Review focus

1. Partial coverage shown as zero instead of `null` (team and player counts).
2. Re-import after source or importer change leaving stale or doubled rows.
3. Synthetic rows colliding with real competition, season or team IDs.
4. Staff sanctions, linked duplicate cards and offsides counted twice.
5. Local paths or private data leaking through errors, logs or responses.
