"""Versioned JSON projection for web replay in source pitch metres."""

from tracking import TrackingSequence, validate_sequence
from tracking.models import BallObservation, PlayerObservation


def _observation(obs: BallObservation | PlayerObservation) -> dict:
    x, y = obs.position if obs.position is not None else (None, None)
    return {"x": x, "y": y, "status": obs.status}


def replay_payload(clip: TrackingSequence) -> dict:
    """Validate a clip and expose only replay fields, preserving order and timing."""
    validate_sequence(clip)
    frames = []
    for frame in clip.frames:
        ball = frame.ball
        frames.append({
            "frameId": frame.frame_id,
            "period": frame.period,
            "timestampUs": frame.timestamp_us,
            "gapBefore": frame.gap_before,
            "players": [
                {"trackId": player.track_id, "teamId": player.team_id, **_observation(player)}
                for player in frame.players
            ],
            "ball": {**_observation(ball), "height": ball.height, "alive": ball.alive},
        })
    return {
        "schemaVersion": 1,
        "pitch": {"length": clip.pitch.length, "width": clip.pitch.width},
        "teams": list(clip.teams),
        "frames": frames,
    }
