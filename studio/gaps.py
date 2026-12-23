"""Where tracks and the ball are missing, for honest presentation of gaps.

A run is a stretch of consecutive samples, within one period, in which a
subject (a track ID or "ball") has no recorded position. Everything the Studio
says about missing data comes from these runs: timeline marks, the on-pitch
notice, the player card and the fade at the edges of a gap.

Fades only change opacity at recorded positions. A marker is never drawn where
no position was recorded, and nothing estimates where a missing subject went.
"""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass

BALL = "ball"
FADE_OUT_US = 160_000   # marker fades over the final recorded samples before a gap
FADE_IN_US = 200_000    # and returns over the first samples after it (slower in, quicker out)


@dataclass(frozen=True)
class Run:
    subject: str          # track ID or "ball"
    team: str | None
    start: int            # first missing sample index
    end: int              # last missing sample index (inclusive)


def _missing(frame, subject, active_only):
    if subject == BALL:
        return frame.ball.position is None
    player = next((p for p in frame.players if p.track_id == subject), None)
    return not active_only if player is None else player.position is None


class Coverage:
    def __init__(self, frames, *, active_only=False):
        # In active lineups a substituted player has no slot. Only explicit
        # missing positions in that lineup indicate a coverage gap.
        self.frames = frames
        subjects = {}
        for frame in frames:
            for p in frame.players:
                subjects.setdefault(p.track_id, p.team_id)
        subjects[BALL] = None
        self.runs = []
        self._by_subject = {}
        for subject, team in subjects.items():
            runs, start = [], None
            for i, frame in enumerate(frames):
                boundary = start is not None and frame.period != frames[start].period
                if boundary:
                    runs.append(Run(subject, team, start, i - 1))
                    start = None
                if _missing(frame, subject, active_only):
                    if start is None:
                        start = i
                elif start is not None:
                    runs.append(Run(subject, team, start, i - 1))
                    start = None
            if start is not None:
                runs.append(Run(subject, team, start, len(frames) - 1))
            if runs:
                self._by_subject[subject] = runs
                self.runs.extend(runs)
        self.runs.sort(key=lambda r: (r.start, r.subject))

    def run_at(self, subject, index):
        for run in self._by_subject.get(subject, ()):
            if run.start <= index <= run.end:
                return run
        return None

    def _next(self, subject, index):
        runs = self._by_subject.get(subject, ())
        i = bisect_right([r.start for r in runs], index)
        return runs[i] if i < len(runs) else None

    def _previous(self, subject, index):
        runs = self._by_subject.get(subject, ())
        i = bisect_left([r.end for r in runs], index) - 1
        return runs[i] if i >= 0 else None

    def opacity(self, subject, playback):
        """1.0 normally; lower near the edges of a gap while the clip plays."""
        if not playback.playing:
            return 1.0
        index, now, times = playback.index, playback.position_us, playback.times
        period = self.frames[index].period
        alpha = 1.0
        upcoming = self._next(subject, index)
        if upcoming is not None and self.frames[upcoming.start].period == period:
            alpha = min(alpha, (times[upcoming.start] - now) / FADE_OUT_US)
        before = self._previous(subject, index)
        if before is not None and before.end + 1 <= index \
                and self.frames[before.end].period == period:
            alpha = min(alpha, (now - times[before.end + 1]) / FADE_IN_US)
        # A present sample must stay visible and selectable even at the edge.
        return max(0.55, min(1.0, alpha))

    def last_and_next(self, subject, index):
        """Source timestamps (µs) of the last sample before and first after the current gap."""
        run = self.run_at(subject, index)
        if run is None:
            return None, None
        last = self.frames[run.start - 1].timestamp_us if run.start > 0 and \
            self.frames[run.start - 1].period == self.frames[run.start].period else None
        back = self.frames[run.end + 1].timestamp_us if run.end + 1 < len(self.frames) and \
            self.frames[run.end + 1].period == self.frames[run.end].period else None
        return last, back

    def duration_us(self, run):
        """Length of a gap in source time, from its first missing sample to the next present one."""
        frames = self.frames
        start = frames[run.start].timestamp_us
        if run.end + 1 < len(frames) and frames[run.end + 1].period == frames[run.start].period:
            return frames[run.end + 1].timestamp_us - start
        return frames[run.end].timestamp_us - start
