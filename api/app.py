"""The read-only /api/v1 application."""

import sqlite3
from contextlib import closing
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, Path, Query, Request
from starlette.middleware.gzip import GZipMiddleware

from api import API_VERSION, errors, footage, models
from api.errors import ApiError, ErrorResponse, not_found
from api.settings import Settings
from api.tracking import replay_window
from database import DatabaseError, connect, current_version, queries
from database.migrate import SCHEMA_VERSION

DESCRIPTION = """Local, read-only access to the MatchLens database.

**Provenance.** Every record names its `source` and the provider's `source_ref`;
`id` is MatchLens's own database key. Sources are StatsBomb Open Data (events),
the DFL/IDSSE Bundesliga sample (tracking) and MatchLens's own synthetic demos,
which carry `synthetic: true` and describe no real football. Match detail gives
the source attribution.

**Null means unknown, never zero.** `event_coverage` decides how counts read:
`bounded` (a complete match snapshot) reports an absent count as 0; `partial`
reports only counts that were observed and leaves the rest null; `unavailable`
and `not_imported` report every statistic as null. An empty event list for a
`not_imported` match does not mean nothing happened. `corners_awarded` is always
null because the source does not record awards.

**Tracking** is read from the original files in windows of up to 60 seconds.
Samples, timestamps, gaps and missing positions are passed through unchanged.
"""

def database_connection(request: Request):
    """One read-only connection and one consistent snapshot per request."""
    conn = connect(request.app.state.settings.db_path, read_only=True)
    with closing(conn):
        conn.execute("BEGIN")
        if current_version(conn) != SCHEMA_VERSION:
            raise DatabaseError("Database schema does not match this version")
        yield conn


def no_query(request: Request):
    if request.query_params:
        names = ", ".join(sorted(name[:60] for name in request.query_params))[:200]
        raise ApiError(422, "invalid_request", f"Unknown query parameters: {names}")


Connection = Annotated[sqlite3.Connection, Depends(database_connection)]
RecordId = Annotated[int, Path(ge=1, le=models.MAX_ID)]
NoQuery = [Depends(no_query)]

router = APIRouter(prefix="/api/v1", responses={
    status: {"model": ErrorResponse} for status in (404, 422, 500, 503)})


def _found(record, what):
    if record is None:
        raise not_found(what)
    return record


@router.get("/health", response_model=models.Health, dependencies=NoQuery)
def health(request: Request):
    """Always 200, so a missing database can be diagnosed."""
    version = None
    try:
        with closing(connect(request.app.state.settings.db_path, read_only=True)) as conn:
            version = current_version(conn)
    except (DatabaseError, sqlite3.Error):
        pass
    available = version == SCHEMA_VERSION
    return dict(status="ok" if available else "degraded", api_version=API_VERSION,
                database="available" if available else "unavailable", schema_version=version)


@router.get("/competitions", response_model=models.Page[models.Competition])
def competitions(conn: Connection, query: Annotated[models.Paging, Query()]):
    return queries.competitions(conn, **query.model_dump())


@router.get("/seasons", response_model=models.Page[models.Season])
def seasons(conn: Connection, query: Annotated[models.SeasonQuery, Query()]):
    return queries.seasons(conn, **query.model_dump())


@router.get("/matches", response_model=models.Page[models.MatchSummary])
def matches(conn: Connection, query: Annotated[models.MatchQuery, Query()]):
    values = query.model_dump()
    for key in ("date_from", "date_to"):
        values[key] = values[key] and values[key].isoformat()
    return queries.matches(conn, **values)


@router.get("/matches/{match_id}", response_model=models.MatchDetail, dependencies=NoQuery)
def match(match_id: RecordId, conn: Connection):
    return _found(queries.match(conn, match_id), "Match")


@router.get("/matches/{match_id}/stats", response_model=models.MatchStats,
            dependencies=NoQuery)
def match_stats(match_id: RecordId, conn: Connection):
    return _found(queries.stats(conn, match_id), "Match")


@router.get("/matches/{match_id}/passing", response_model=models.MatchPassing)
def match_passing(match_id: RecordId, conn: Connection,
                  query: Annotated[models.PassingQuery, Query()]):
    low, high = query.minute_from, query.minute_to
    if low is not None and high is not None and low > high:
        raise ApiError(422, "invalid_request", "minute_from must not exceed minute_to.")
    return _found(queries.passing(conn, match_id, **query.model_dump()), "Match")


@router.get("/matches/{match_id}/events", response_model=models.EventPage)
def match_events(match_id: RecordId, conn: Connection,
                 query: Annotated[models.EventQuery, Query()]):
    return _found(queries.events(conn, match_id, **query.model_dump()), "Match")


@router.get("/matches/{match_id}/lineups", response_model=models.Lineups,
            dependencies=NoQuery)
def match_lineups(match_id: RecordId, conn: Connection):
    return _found(queries.lineups(conn, match_id), "Match")


@router.get("/matches/{match_id}/tracking", response_model=models.Tracking)
def match_tracking(match_id: RecordId, request: Request, conn: Connection,
                   query: Annotated[models.TrackingQuery, Query()]):
    identity = _found(queries.match_identity(conn, match_id), "Match")
    rows = queries.tracking_sequences(conn, match_id)
    conn.execute("COMMIT")  # do not hold the read lock while large files are read
    window = replay_window(request.app.state.settings, rows, query.period, query.start,
                           query.seconds)
    return dict(identity, **window, sequences=[
        queries.sequence_summary(row, identity["synthetic"]) for row in rows])


@router.get("/teams", response_model=models.Page[models.Team])
def teams(conn: Connection, query: Annotated[models.TeamQuery, Query()]):
    return queries.teams(conn, **query.model_dump())


@router.get("/teams/{team_id}", response_model=models.TeamDetail, dependencies=NoQuery)
def team(team_id: RecordId, conn: Connection):
    return _found(queries.team(conn, team_id), "Team")


@router.get("/players", response_model=models.Page[models.Player])
def players(conn: Connection, query: Annotated[models.PlayerQuery, Query()]):
    return queries.players(conn, **query.model_dump())


@router.get("/players/{player_id}", response_model=models.PlayerDetail, dependencies=NoQuery)
def player(player_id: RecordId, conn: Connection):
    return _found(queries.player(conn, player_id), "Player")


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title="MatchLens API", version=API_VERSION, description=DESCRIPTION,
                  redoc_url=None, lifespan=footage.lifespan)
    app.state.settings = settings
    app.state.jobs = {}
    app.state.verified = {}
    app.include_router(footage.router)
    errors.install(app)
    app.include_router(router)
    app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=5)  # loopback: favour speed
    app.add_middleware(errors.LocalHostMiddleware)  # outermost
    return app
