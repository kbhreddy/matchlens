"""Where play resumes after a source dead-ball stoppage. No display dependency.

During a stoppage the DFL source holds the ball where play stopped, then jumps
to the restart spot. Nothing here estimates the ball's path. The marker uses
the first live sample after the stoppage: its ball position, and the player
whose DFL restart event backs it. A type such as "Throw-in" and the taker are
named only when that event's player is recorded at the spot near the event
time. Otherwise it reads "Restart" with no taker.
"""

from dataclasses import dataclass
from math import dist

from tracking.models import Point

TAKER_M = 3.0             # the event's player must be recorded this close to the spot
BEFORE_US = 2_000_000     # the event may be logged this long before the live sample
AFTER_US = 8_000_000      # or this long after it: the source can mark the ball live
                          # while the taker already holds it, before the logged throw
RESTART_TYPES = {"ThrowIn": "Throw-in", "CornerKick": "Corner", "FreeKick": "Free kick",
                 "GoalKick": "Goal kick", "KickOff": "Kickoff", "Penalty": "Penalty"}


@dataclass(frozen=True)
class Restart:
    start: int             # first dead sample index
    index: int             # first live sample after the stoppage
    spot: Point            # recorded ball position at that sample
    taker: str | None      # track ID of the event's player, when the event backs it
    label: str


def _backed(frame, spot, events):
    """(label, track ID) from a restart event whose player stands at the spot, else None.

    Both the event time and the event's player must agree with the tracking:
    a nearby event by someone elsewhere, or a different restart by the same
    player later on, does not name this one.
    """
    near = sorted(((dist(p.position, spot), p) for p in frame.players
                   if p.position is not None and p.player_id is not None), key=lambda item: item[0])
    for d, player in near:
        if d > TAKER_M:
            break
        for event in events or ():
            offset = event.timestamp_us - frame.timestamp_us
            if (event.source_type in RESTART_TYPES and event.period == frame.period
                    and event.player_id == player.player_id and -BEFORE_US <= offset <= AFTER_US):
                return RESTART_TYPES[event.source_type], player.track_id
    return None


def find_restarts(frames, events=()):
    """Stoppages whose restart sample lies inside the clip, in order."""
    found, start = [], None
    for i, frame in enumerate(frames):
        if start is not None and frame.period != frames[start].period:
            start = None
        if frame.ball.alive is False:
            if start is None:
                start = i
            continue
        if start is not None and frame.ball.alive and frame.ball.position is not None:
            spot = frame.ball.position
            label, taker = _backed(frame, spot, events) or ("Restart", None)
            found.append(Restart(start, i, spot, taker, label))
        start = None
    return found


def restart_during(restarts, index):
    """The restart that ends the stoppage containing sample index, if any."""
    return next((r for r in restarts if r.start <= index < r.index), None)
