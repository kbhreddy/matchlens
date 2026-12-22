"""Playback tests use a fake monotonic clock, never real delays."""

import unittest
from dataclasses import replace

from tracking.models import BallObservation, PitchDimensions, TrackingFrame, TrackingSequence
from tracking.playback import Playback, SPEEDS


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        frames = tuple(TrackingFrame(i, t, 1, (), BallObservation((i, 0), "synthetic"))
                       for i, t in enumerate((80000, 120000, 195000, 200000, 400000)))
        self.seq = TrackingSequence("demo", "synthetic", "metres", PitchDimensions(105, 68),
                                    (), frames, 25)
        self.p = Playback(self.seq, clock=lambda: self.now)

    def advance(self, us):
        self.now += us * 1000
        self.p.update()

    def test_variable_intervals_and_repeated_seek(self):
        for _ in range(2):
            for us, expected in [(115000, 2), (39999, 0), (40000, 1), (119999, 2),
                                 (120000, 3), (999999, 4), (-1, 0)]:
                self.p.seek(us)
                self.assertIs(self.p.frame, self.seq.frames[expected])
        self.assertEqual(self.p.frame.timestamp_us, 80000)

    def test_speed_pause_and_resume_between_samples(self):
        p = self.p
        p.play()
        self.now += 35000000
        p.set_speed(.5)
        self.advance(10000)
        self.assertEqual((p.index, p.position_us), (1, 40000))
        self.now += 6000000
        p.pause()
        self.advance(9000000)
        self.assertEqual(p.position_us, 43000)
        p.set_speed(2)
        p.play()
        self.advance(36000)
        self.assertEqual((p.index, p.position_us), (2, 115000))

    def test_render_cadence_independence_and_seek_while_running(self):
        for speed in SPEEDS:
            for count in (1, 7, 137):
                self.now = 0
                p = Playback(self.seq, clock=lambda: self.now)
                p.set_speed(speed)
                p.play()
                for i in range(1, count + 1):
                    self.now = 120000000 * i // count
                    p.update()
                self.assertEqual(p.position_us, int(speed * 120000))
                p.seek_frame(1)
                self.now += 4000000
                p.update()
                self.assertEqual(p.position_us, 40000 + 4000 * speed)

    def test_step_and_end_replay(self):
        p = self.p
        p.step(-1)
        self.assertEqual(p.index, 0)
        p.play()
        self.advance(41991)
        p.step(1)
        self.assertFalse(p.playing)
        self.assertEqual(p.position_us, 115000)
        p.step(-1)
        self.assertEqual(p.index, 1)
        p.play()
        self.advance(500000)
        self.assertFalse(p.playing)
        p.step(1)
        self.assertEqual(p.index, 4)
        p.play()
        self.assertEqual(p.position_us, 0)

    def test_period_reset_and_recording_gap(self):
        first = self.seq.frames[0]
        frames = (first, replace(first, frame_id=9, timestamp_us=580000, gap_before=True),
                  replace(first, period=2, timestamp_us=0))
        p = Playback(replace(self.seq, frames=frames))
        for time, gap, index in [(39999, False, 0), (40000, True, 0), (499999, True, 0),
                                 (500000, False, 1), (540000, False, 2)]:
            p.seek(time)
            self.assertEqual((p.in_gap, p.index), (gap, index))
        self.assertEqual((p.frame.period, p.frame.timestamp_us), (2, 0))
        p.step(-1)
        self.assertEqual(p.frame.frame_id, 9)
        p.seek(320000)
        p.step(-1)
        self.assertEqual(p.position_us, 0)
        p.seek(320000)
        p.step(1)
        self.assertEqual(p.position_us, 500000)

    def test_single_sample_and_invalid_commands(self):
        p = Playback(replace(self.seq, frames=self.seq.frames[:1]))
        p.play()
        self.assertFalse(p.playing)
        for command, value in [(p.seek_frame, -1), (p.set_speed, 0), (p.seek, 0.2), (p.step, 2)]:
            with self.assertRaises(ValueError):
                command(value)
