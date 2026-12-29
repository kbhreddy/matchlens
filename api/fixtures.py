"""Only fixture metadata crosses this boundary. No media, tracking or event data."""

import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime
from http.client import HTTPException, HTTPSConnection

from database import DatabaseError, connect

# API-Football v3 ID -> canonical name, country, StatsBomb ID.
LEAGUES = {
    39: ("Premier League", "England", "2"),
    140: ("La Liga", "Spain", "11"),
    78: ("Bundesliga", "Germany", "9"),
    135: ("Serie A", "Italy", "12"),
    61: ("Ligue 1", "France", "7"),
}
DEMO = dict(key="demo", league="Synthetic demo", season="Demo", home="Northbank FC",
            away="Harbour United", date="", source="Synthetic")
# A tracking preview of any permitted clip. It names no club, league or season,
# and is never listed among the verified fixtures.
UNVERIFIED = dict(key="unverified", unverified=True, league="", season="", date="",
                  home="HOME", away="AWAY", source="Unverified")

# Reviewed finished league fixtures without a local event feed. Only public
# metadata belongs here. Never accept fixture fields or URLs from the client.
# https://www.premierleague.com/en/news/4803750/how-to-watch-follow-man-utd-v-forest
# https://www.skysports.com/football/man-utd-vs-n-forest/report/559611
REVIEWED = (
    ("official-4803750", 39, "2026/2027", "2026-12-27", "Manchester United", "Nottingham Forest"),
)


class FixtureError(Exception):
    """User-facing status without raw provider responses or request headers."""


def configured():
    return bool(os.environ.get("API_FOOTBALL_KEY", "").strip())


def _fixture(key, league, season, home, away, day, source):
    year = int(season[:4])
    if (season != f"{year}/{year + 1}" or not 1900 <= year <= date.today().year
            or not date(year, 7, 1) <= day < date(year + 1, 9, 1)
            or day > date.today() or home == away
            or not all(isinstance(s, str) and 0 < len(s.strip()) <= 120 for s in (home, away))):
        raise ValueError
    return dict(key=key, league=league, season=season, home=home, away=away,
                date=day.isoformat(), source=source)


def local_fixtures(path):
    """Validate provider identity against the competition as well as the season."""
    try:
        with closing(connect(path, read_only=True)) as conn:
            rows = conn.execute("""
                SELECT m.id, src.key, c.source_ref, c.name, c.country, s.name,
                       h.name, a.name, m.match_date
                FROM matches m JOIN sources src ON src.id=m.source_id
                JOIN seasons s ON s.id=m.season_id
                JOIN competitions c ON c.id=s.competition_id AND c.source_id=m.source_id
                JOIN teams h ON h.id=m.home_team_id JOIN teams a ON a.id=m.away_team_id
                WHERE src.is_synthetic=0 ORDER BY m.match_date DESC, m.id""").fetchall()
    except (DatabaseError, sqlite3.Error):
        return []
    fixtures = []
    for mid, src, ref, league, country, season, home, away, day in rows:
        if src == "dfl-idsse" and (ref, league, country) in (
            ("DFL-COM-000001", "Bundesliga", "Germany"),
            ("DFL-COM-000001", "1. Bundesliga", "Germany"),
        ):
            provider = "DFL"
        elif src == "statsbomb" and (league, country, ref) in LEAGUES.values():
            provider = "StatsBomb"
        else:
            continue
        try:
            fixtures.append(_fixture(f"local-{mid}", league, season, home, away,
                                     date.fromisoformat(day), provider))
        except (ValueError, TypeError):
            continue
    return fixtures


def upload_fixtures(path):
    """Offer reviewed metadata even when no database or API key is available."""
    items = local_fixtures(path)
    for key, league_id, season, day, home, away in REVIEWED:
        try:
            name, _, _ = LEAGUES[league_id]
            item = _fixture(key, name, season, home, away, date.fromisoformat(day),
                            "League schedule")
        except (KeyError, ValueError, TypeError):
            continue
        if not any(all(row[k] == item[k] for k in ("league", "date", "home", "away"))
                   for row in items):
            items.append(item)
    return sorted(items, key=lambda item: item["date"], reverse=True)


def _shirts(conn, key, fixture_id, teams):
    """Optional lineup colours, joined by team IDs even if the response order differs."""
    try:
        ids = {side: teams[side]["id"] for side in ("home", "away")}
        if any(type(i) is not int or i < 1 for i in ids.values()) or len(set(ids.values())) != 2:
            return None
        conn.request("GET", f"/fixtures/lineups?fixture={fixture_id}",
                     headers={"x-apisports-key": key})
        response = conn.getresponse()
        if response.status != 200:
            return None
        payload = json.loads(response.read(2_000_001))
        if payload.get("errors") or len(payload["response"]) != 2:
            return None
        colours = {}
        for row in payload["response"]:
            team = row["team"]
            value = team["colors"]["player"]["primary"]
            if type(team["id"]) is not int or not re.fullmatch("[0-9a-fA-F]{6}", value):
                return None
            colours[team["id"]] = "#" + value.lower()
        return {side: colours[i] for side, i in ids.items()}
    except (OSError, HTTPException, KeyError, TypeError, ValueError,
            AttributeError, RecursionError):
        return None


def lookup(fixture_id: int):
    """Explicit server-side fixture and kit lookup. Never follow redirects with credentials."""
    key = os.environ.get("API_FOOTBALL_KEY", "").strip()
    if not key:
        raise FixtureError("API-Football is not configured. Choose a local fixture.")
    if type(fixture_id) is not int or not 1 <= fixture_id <= 999_999_999:
        raise FixtureError("Enter a valid API-Football fixture ID.")
    conn = HTTPSConnection("v3.football.api-sports.io", timeout=8)
    try:
        conn.request("GET", f"/fixtures?id={fixture_id}", headers={"x-apisports-key": key})
        response = conn.getresponse()
        if response.status != 200:
            raise FixtureError("API-Football lookup failed. Check access and quota.")
        payload = json.loads(response.read(2_000_001))
        if payload.get("errors"):
            raise FixtureError("API-Football rejected this lookup. Check access and quota.")
        [item] = payload["response"]
        fixture, league = item["fixture"], item["league"]
        name, country, _ = LEAGUES[league["id"]]
        if (fixture["id"] != fixture_id or league["name"] != name or league["country"] != country
                or fixture["status"]["short"] != "FT"):
            raise ValueError
        year = league["season"]
        result = _fixture(f"football-{fixture_id}", name, f"{year}/{year + 1}",
                        item["teams"]["home"]["name"], item["teams"]["away"]["name"],
                        datetime.fromisoformat(fixture["date"]).date(), "API-Football")
        shirts = _shirts(conn, key, fixture_id, item["teams"])
        if shirts:
            result["shirts"] = shirts
        return result
    except (OSError, HTTPException):
        raise FixtureError("API-Football is unavailable. Try a local fixture.") from None
    except (TypeError, KeyError, ValueError, AttributeError, OverflowError, RecursionError):
        raise FixtureError("Choose a finished match from a supported top-five league.") from None
    finally:
        conn.close()
