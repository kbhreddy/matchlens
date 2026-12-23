"""Where play resumes after a source dead-ball stoppage. No display dependency.

During a stoppage the DFL source holds the ball where play stopped, then jumps
to the restart spot. Nothing here estimates the ball's path. The marker uses
the first live sample after the stoppage: its ball position, and the player
recorded beside it. A type such as "Throw-in" is named only when the DFL event
feed has a matching restart event close in time. Otherwise it reads "Restart".
"""

from dataclasses import dataclass
from math import dist

from tracking.models import Point

TAKER_M = 1.5          # a player this close to the ball at the restart sample takes it
EVENT_WINDOW_US = 2_000_000   # any restart event this close to the live sample
TAKER_WINDOW_US = 8_000_000   # or one by the recorded taker up to this long after it
RESTART_TYPES = {"ThrowIn": "Throw-in", "CornerKick": "Corner", "FreeKick": "Free kick",
                 "GoalKick": "Goal kick", "KickOff": "Kickoff", "Penalty": "Penalty"}


@dataclass(frozen=True)
class Restart:
    start: int             # first dead sample index
    index: int             # first live sample after the stoppage
    spot: Point            # recorded ball position at that sample
    taker: str | None      # track ID beside the ball at that sample
    label: str


def _label(frames, index, taker_player, events):
    # The source can mark the ball live a few seconds before the logged throw,
    # while the taker already holds it, so the taker's own event also counts.
    frame = frames[index]
    best = None
    for event in events or ():
        kind = RESTART_TYPES.get(event.source_type)
        offset = event.timestamp_us - frame.timestamp_us
        near = abs(offset) <= EVENT_WINDOW_US
        by_taker = taker_player is not None and event.player_id == taker_player and 0 <= offset <= TAKER_WINDOW_US
        if kind and event.period == frame.period and (near or by_taker) \
                and (best is None or abs(offset) < best[0]):
            best = abs(offset), kind
    return best[1] if best else "Restart"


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
            near = [(dist(p.position, spot), p) for p in frame.players if p.position]
            d, taker = min(near, default=(float("inf"), None), key=lambda item: item[0])
            taker = taker if d <= TAKER_M else None
            found.append(Restart(start, i, spot, taker and taker.track_id,
                                 _label(frames, i, taker and taker.player_id, events)))
        start = None
    return found


def restart_during(restarts, index):
    """The restart that ends the stoppage containing sample index, if any."""
    return next((r for r in restarts if r.start <= index < r.index), None)
