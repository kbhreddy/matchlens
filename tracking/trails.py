"""Recent contiguous samples for one track. No inferred positions."""

from .models import PlayerObservation, Point, TrackingFrame

TRAIL_SECONDS = 4


def observation(frame: TrackingFrame, track_id: str) -> PlayerObservation | None:
    return next((p for p in frame.players if p.track_id == track_id), None)


def trail(frames: tuple[TrackingFrame, ...], index: int, track_id: str) -> tuple[Point, ...]:
    """Walk back from the displayed sample so seeking cannot leave future points."""
    current = frames[index]
    selected = observation(current, track_id)
    if selected is None or selected.position is None:
        return ()
    points = []
    cutoff = current.timestamp_us - TRAIL_SECONDS * 1_000_000
    for i in range(index, -1, -1):
        frame = frames[i]
        if frame.period != current.period or frame.timestamp_us < cutoff:
            break
        player = observation(frame, track_id)
        if (player is None or player.position is None or player.player_id != selected.player_id
                or player.team_id != selected.team_id or player.status != selected.status):
            break
        points.append(player.position)
        if frame.gap_before:
            break
    return tuple(reversed(points))
