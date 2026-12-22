"""Display-only motion between recorded samples.

While the clip plays, each marker is drawn on the straight line between the
displayed sample and the next one, at the playhead's fraction of that interval.
This changes only where markers are drawn between two real samples. It never
alters source data, coordinates in the player card, or trails.

No blending happens when it could suggest movement that was not recorded:
- when paused, stepping or scrubbing (the exact recorded sample is shown)
- across a recording gap, a period boundary or the end of the clip
- outside the synthetic demo or beyond its 40 ms sample interval
- when either sample lacks a position (missing players and ball are omitted)
- when the track's team, identity or status differs between the two samples
"""

from dataclasses import dataclass

from tracking.models import Point
from tracking.trails import observation


@dataclass(frozen=True)
class Shown:
    players: dict          # track_id -> displayed point in metres
    ball: Point | None
    fraction: float        # 0 when showing a recorded sample exactly


def _between(a, b, f):
    return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f


def next_sample(playback):
    """The following sample and the playhead's fraction towards it, or (None, 0)."""
    if not playback.playing or playback.in_gap:
        return None, 0.0
    i = playback.index
    frames = playback.frames
    if i + 1 >= len(frames):
        return None, 0.0
    current, following = frames[i], frames[i + 1]
    if following.period != current.period or following.gap_before:
        return None, 0.0
    span = playback.times[i + 1] - playback.times[i]
    if not 0 < span <= 40_000:  # one 25 Hz demo interval
        return None, 0.0
    fraction = (playback.position_us - playback.times[i]) / span
    return following, min(1.0, max(0.0, fraction))


def shown(frame, playback=None):
    """Positions to draw for frame, blended towards the next sample while playing."""
    following, f = next_sample(playback) if playback is not None else (None, 0.0)
    players = {}
    for p in frame.players:
        if p.position is None:
            continue
        point = p.position
        if p.status == "synthetic" and following is not None and f > 0:
            q = observation(following, p.track_id)
            if (q is not None and q.position is not None
                    and (q.team_id, q.player_id, q.status) == (p.team_id, p.player_id, p.status)):
                point = _between(p.position, q.position, f)
        players[p.track_id] = point
    ball = frame.ball.position
    if ball is not None and following is not None and f > 0:
        nxt = following.ball.position
        if nxt is not None and following.ball.status == frame.ball.status == "synthetic":
            ball = _between(ball, nxt, f)
    return Shown(players, ball, f if following is not None else 0.0)
