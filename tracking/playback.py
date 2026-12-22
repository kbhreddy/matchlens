"""Deterministic replay of validated sequences, independent of display cadence."""

from bisect import bisect_right
from time import monotonic_ns

from .models import TrackingSequence

SPEEDS = (0.25, 0.5, 1, 1.5, 2)


class Playback:
    """Call update before drawing. Transport commands preserve the exact playhead."""

    def __init__(self, sequence: TrackingSequence, index=0, *, clock=monotonic_ns):
        self.frames = sequence.frames
        if not self.frames:
            raise ValueError("Cannot replay an empty sequence")
        self._clock = clock
        self.speed = 1
        self.playing = False
        # Keep source times intact. Join periods with one nominal display interval
        # (one microsecond without cadence metadata), never a fabricated half-time.
        interval = max(1, round(1_000_000 / sequence.sample_rate_hz)) if sequence.sample_rate_hz else 1
        self.times = [0]
        self._gaps = {}
        for i in range(len(self.frames) - 1):
            previous, frame = self.frames[i], self.frames[i + 1]
            delta = frame.timestamp_us - previous.timestamp_us
            if frame.period != previous.period:
                delta = interval
            elif frame.gap_before:
                self._gaps[i] = self.times[i] + interval
            self.times.append(self.times[i] + delta)
        self.duration_us = self.times[-1]
        self.seek_frame(index)

    @property
    def frame(self):
        return self.frames[self.index]

    @property
    def in_gap(self):
        return self.index in self._gaps and self.position_us >= self._gaps[self.index]

    def _locate(self, position):
        self.position_us = position
        self.index = bisect_right(self.times, position) - 1
        if position == self.duration_us:
            self.playing = False

    def update(self):
        if self.playing:
            elapsed_ns = self._clock() - self._started_ns
            # Scale elapsed time from a fixed anchor instead of adding rounded ticks.
            elapsed_us = elapsed_ns * int(4 * self.speed) // 4000
            self._locate(min(self.duration_us, self._anchor_us + elapsed_us))

    def _anchor(self):
        self._anchor_us = self.position_us
        self._started_ns = self._clock()

    def play(self):
        if self.playing or not self.duration_us:
            return
        if self.position_us == self.duration_us:
            self.seek_frame(0)
        self._anchor()
        self.playing = True

    def pause(self):
        self.update()
        self.playing = False

    def set_speed(self, speed):
        if speed not in SPEEDS or isinstance(speed, bool):
            raise ValueError("Unsupported playback speed")
        self.update()
        self.speed = speed
        self._anchor()

    def seek(self, time_us: int):
        """Seek on the clip timeline, clamping to the first and last samples."""
        if type(time_us) is not int:
            raise ValueError("Expected integer microseconds")
        self._locate(max(0, min(self.duration_us, time_us)))
        self._anchor()

    def seek_frame(self, index: int):
        if type(index) is not int or not 0 <= index < len(self.frames):
            raise ValueError("Frame index outside sequence")
        self.seek(self.times[index])

    def step(self, direction: int):
        if type(direction) is not int or direction not in (-1, 1):
            raise ValueError("Expected a single step")
        # Step from the sample actually displayed when the user pressed the key.
        self.playing = False
        target = self.index if self.in_gap and direction < 0 else self.index + direction
        self.seek_frame(max(0, min(len(self.frames) - 1, target)))
