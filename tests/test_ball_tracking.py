"""Measured close and wide shots on the same clock, without detector weights."""

import unittest
from importlib.util import find_spec

if not all(find_spec(m) for m in ("cv2", "numpy", "scipy")):
    raise unittest.SkipTest("Video dependencies missing")

import cv2 as cv  # noqa: E402
import numpy as np  # noqa: E402

from api.ball_tracking import BallTrack  # noqa: E402


class BallTracking(unittest.TestCase):
    def sequence(self, scale=1, step=40, colour=(20, 230, 233), second=False):
        track = BallTrack()
        frames, images = [], []
        for i in range(16):
            image = np.full((360 * scale, 640 * scale, 3), (45, 118, 45), np.uint8)
            radius = (24 if i < 6 else 4) * scale
            x, y = (200 + 4 * i) * scale, 175 * scale
            cv.line(image, (0, 95 * scale), (639 * scale, 145 * scale), (240, 245, 250), 2 * scale)
            if i != 10:
                cv.circle(image, (x, y), radius, colour, -1)
            if second and i >= 6:
                cv.circle(image, (x, y + 90 * scale), radius, colour, -1)
            boxes = [(x - radius, y - radius, 2 * radius, 2 * radius, 0.9)] if i < 6 else []
            track.observe(image, boxes, i * step)
            players = [dict(x=15, y=30, w=20 * scale, h=60 * scale)] if i >= 6 else []
            frames.append(dict(ms=i * step, ball=None, players=players, cut=i == 6, gap=False))
            images.append(image)
        track.resolve(frames, images)
        return frames

    def test_close_up_teaches_wide_view_without_filling_a_miss(self):
        for scale, step, colour in [(1, 40, (20, 230, 233)), (2, 20, (230, 90, 240))]:
            frames = self.sequence(scale, step, colour)
            for i, f in enumerate(frames):
                if i == 10:
                    self.assertIsNone(f["ball"])
                    continue
                ball = f["ball"]
                self.assertIsNotNone(ball)
                self.assertEqual((ball["x"], ball["y"]), ((200 + 4 * i) * scale, 175 * scale))
                self.assertGreaterEqual(ball["radius"], (24 if i < 6 else 4) * scale)

    def test_unresolved_competing_paths_are_not_selected(self):
        self.assertTrue(all(f["ball"] is None for f in self.sequence(second=True)[6:]))

    def test_white_ball_between_pitch_lines(self):
        frames = self.sequence(colour=(240, 245, 250))
        self.assertEqual([i for i, f in enumerate(frames) if not f["ball"]], [10])

    def test_single_false_detection_cannot_seed_a_whole_clip(self):
        track = BallTrack()
        images, frames = [], []
        for i in range(12):
            image = np.full((360, 640, 3), (55, 130, 45), np.uint8)
            cv.circle(image, (120 + i * 4, 145), 5, (0, 220, 240), -1)
            track.observe(image, [(115, 140, 11, 11, 0.9)] if not i else [], i * 40)
            frames.append(
                dict(
                    ms=i * 40,
                    players=[dict(x=20, y=30, w=20, h=70)],
                    cut=False,
                    gap=False,
                    ball=None,
                )
            )
            images.append(image)
        track.resolve(frames, images)
        self.assertFalse(any(f["ball"] for f in frames))

    def test_direct_detections_cannot_support_one_another_through_a_reset(self):
        for reset in ("cut", "gap"):
            track = BallTrack()
            image = np.full((120, 240, 3), (90, 195, 200), np.uint8)
            frames = []
            for i in range(8):
                track.observe(image, [(15, 15, 20, 20, 0.95)], i * 40)
                frames.append(dict(ms=i * 40, players=[], ball=None, cut=False, gap=False))
            frames[1][reset] = True
            track.resolve(frames, [image] * 8)
            self.assertIsNone(frames[0]["ball"])
            self.assertIsNotNone(frames[1]["ball"])

    def test_sponsor_on_close_up_cannot_seed_ball(self):
        track = BallTrack()
        frames = []
        image = np.full((200, 320, 3), (60, 140, 40), np.uint8)
        cv.circle(image, (160, 100), 15, (230, 245, 240), -1)
        for ms in range(0, 500, 40):
            track.observe(image, [(145, 85, 30, 30, 0.97)], ms, [(80, 10, 150, 175, 0.9)])
            frames.append(dict(ms=ms, cut=False, gap=False, ball=None, players=[]))
        track.resolve(frames, [image] * len(frames))
        self.assertFalse(any(f["ball"] for f in frames))

    def test_white_shot_with_motion_blur_and_one_wrong_detector_hit(self):
        track = BallTrack()
        frames, images = [], []
        for ms in range(0, 480, 20):
            image = np.full((360, 640, 3), (45, 118, 45), np.uint8)
            x = 70 + ms // 2
            cv.ellipse(image, (x, 120), (9, 3), 0, 0, 360, (240, 245, 245), -1)
            boxes = [(x - 9, 111, 18, 18, 0.9)] if ms < 120 else []
            if boxes:
                cv.circle(image, (x, 120), 9, (240, 245, 245), -1)
            wrong = None
            if ms == 300:
                boxes = [(10, 300, 12, 12, 0.31)]
                wrong = dict(x=16, y=306, radius=6, score=0.31)
            track.observe(image, boxes, ms)
            frames.append(
                dict(
                    ms=ms,
                    cut=ms == 120,
                    gap=False,
                    ball=wrong,
                    players=[dict(x=20, y=220, w=30, h=60)],
                )
            )
            images.append(image)
        track.resolve(frames, images)
        self.assertEqual([f["ball"]["x"] for f in frames], [70 + f["ms"] // 2 for f in frames])
