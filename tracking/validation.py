"""Shared validation for tracking sources. Never clip out-of-play positions."""

from math import isfinite
from sys import float_info
from typing import get_args

from .models import (BallObservation, PitchDimensions, PlayerObservation, PlayerProfile, Status,
                     TrackingError, TrackingFrame, TrackingSequence)

STATUSES = get_args(Status)


def require(condition, message):
    if not condition:
        raise TrackingError(message)


def number(value):
    return ((type(value) is int and abs(value) <= float_info.max)
            or (type(value) is float and isfinite(value)))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_pitch(pitch):
    require(isinstance(pitch, PitchDimensions) and
            all(number(v) and v > 0 for v in (pitch.length, pitch.width)),
            "Expected positive finite pitch dimensions")


def _position(obs):
    require(obs.status in STATUSES, "Invalid observation status")
    point = obs.position
    require((point is None) == (obs.status == "missing"), "Position disagrees with status")
    if point is not None:
        require(isinstance(point, tuple) and len(point) == 2 and all(map(number, point)),
                "Expected two finite coordinates")
    if obs.confidence is not None:
        require(point is not None and number(obs.confidence) and 0 <= obs.confidence <= 1,
                "Invalid confidence")


def validate_sequence(sequence: TrackingSequence) -> None:
    validate_pitch(sequence.pitch)
    require(all(map(_text, (sequence.sequence_id, sequence.source, sequence.source_coordinates))),
            "Invalid sequence metadata")
    require(sequence.match_id is None or _text(sequence.match_id), "Invalid match ID")
    rate = sequence.sample_rate_hz
    require(rate is None or (number(rate) and rate > 0), "Invalid sample rate")
    teams = sequence.teams
    require(isinstance(teams, tuple) and all(map(_text, teams)) and len(set(teams)) == len(teams),
            "Invalid or duplicate team IDs")
    require(isinstance(sequence.frames, tuple) and sequence.frames, "Expected at least one frame")
    roster = {}
    for profile in sequence.profiles:
        require(isinstance(profile, PlayerProfile) and profile.team_id in teams
                and all(map(_text, (profile.player_id, profile.name, profile.short_name, profile.shirt)))
                and profile.player_id not in roster, "Invalid or duplicate player profile")
        roster[profile.player_id] = profile.team_id
    previous = None
    player_teams = {}
    known_teams, known_players = {}, {}
    for index, frame in enumerate(sequence.frames):
        try:
            require(isinstance(frame, TrackingFrame), "Invalid frame")
            require(type(frame.period) is int and frame.period > 0, "Invalid period")
            require(type(frame.gap_before) is bool, "Invalid gap flag")
            for name in ("frame_id", "timestamp_us"):
                value = getattr(frame, name)
                require(type(value) is int and value >= 0, f"Invalid {name}")
                if previous and previous.period == frame.period:
                    require(value > getattr(previous, name), f"Non-increasing {name}")
            require(previous is None or frame.period >= previous.period, "Period reversal")
            require(isinstance(frame.ball, BallObservation), "Missing ball record")
            _position(frame.ball)
            height = frame.ball.height
            require(height is None or (frame.ball.position is not None and number(height)
                                       and height >= 0), "Invalid ball height")
            require(frame.ball.alive is None or type(frame.ball.alive) is bool, "Invalid ball status")
            require(isinstance(frame.players, tuple), "Invalid players")
            tracks, players = set(), set()
            for obs in frame.players:
                require(isinstance(obs, PlayerObservation), "Invalid player record")
                _position(obs)
                track = obs.track_id
                require(_text(track) and track not in tracks, "Invalid or duplicate track ID")
                tracks.add(track)
                if obs.team_id is not None:
                    require(obs.team_id in teams and
                            known_teams.setdefault(track, obs.team_id) == obs.team_id,
                            f"Unknown or inconsistent team for {track}")
                if obs.player_id is not None:
                    require(_text(obs.player_id) and obs.player_id not in players and
                            known_players.setdefault(track, obs.player_id) == obs.player_id,
                            f"Duplicate or inconsistent player for {track}")
                    if obs.player_id in roster:
                        require(roster[obs.player_id] == obs.team_id, "Profile team mismatch")
                    players.add(obs.player_id)
                player = known_players.get(track)
                team = known_teams.get(track)
                if player is not None and team is not None:
                    require(player_teams.setdefault(player, team) == team,
                            f"Inconsistent team for player {player}")
            previous = frame
        except TrackingError as exc:
            raise TrackingError(f"Frame index {index}: {exc}") from exc
