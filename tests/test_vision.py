"""Pixel observations and timing invariants, offline and without external weights."""

import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import Mock, patch

if not find_spec("cv2") or not find_spec("numpy"):
    raise unittest.SkipTest("Optional video dependencies missing")

import cv2 as cv  # noqa: E402
import numpy as np  # noqa: E402

from api.detection import Kits, Tracks, YoloX, shirt_number  # noqa: E402
from api.vision_worker import Scene, analyze, ball_observation  # noqa: E402


class Observations(unittest.TestCase):
    def test_digits_need_clear_pixels(self):
        im = np.full((42, 65, 3), 40, np.uint8)
        self.assertIsNone(shirt_number(im))
        for number in [1, 7, 10, 19, 23, 44, 65, 90, 98]:
            crop = cv.putText(im.copy(), str(number), (6, 33), 0, 1.2, (245, 245, 245), 2)
            self.assertEqual(shirt_number(crop), number)
            self.assertIsNone(shirt_number(cv.resize(crop, (9, 12))))

    def test_kit_ambiguity_and_unsupported_colours(self):
        kits = Kits()
        white, red = [230, 230, 230], [30, 40, 250]
        self.assertEqual(kits.classify([white] * 6), [None] * 6)
        teams = kits.classify([white, red] * 4)
        self.assertEqual(set(teams), {"A", "B"})
        self.assertEqual(kits.classify([red, [0, 0, 0], white]), [teams[1], None, teams[0]])

    def test_tracks_are_one_to_one_and_never_fill_an_occlusion(self):
        tracks = Tracks()

        def update(ms, *xs):
            players = [dict(x=x, y=20, h=28, team="A") for x in xs]
            tracks.update(players, ms)
            return [p["id"] for p in players]

        self.assertEqual(update(0, 20, 42), [1, 2])
        self.assertEqual(update(50, 25, 37), [1, 2])
        self.assertEqual(update(100, 30, 32), [1, 2])
        self.assertEqual(update(150, 27, 35), [2, 1])
        self.assertEqual(update(200), [])
        self.assertEqual(update(250, 45), [1])
        self.assertEqual(update(700, 45, 46), [3, 4])

    def test_scene_resets_and_missing_ball(self):
        field = np.full((180, 400, 3), [30, 120, 40], np.uint8)
        detector = Mock()
        boxes = [(28, 31, 12, 30, 0.9)]
        detector.detect.return_value = boxes, [(42, 60, 6, 6, 0.83)]
        scene = Scene(detector)
        first = scene.frame(field, 0, 13, False)
        self.assertEqual(first["ball"]["x"], 45)
        self.assertIsNone(first["players"][0]["pitch"])
        detector.detect.return_value = boxes, []
        second = scene.frame(field, 50, 14, False)
        self.assertIsNone(second["ball"])
        self.assertEqual(second["players"][0]["id"], 1)
        self.assertEqual(scene.frame(field, 100, 15, True)["players"][0]["id"], 2)
        self.assertEqual(scene.frame(field, 300, 19, False)["players"][0]["id"], 3)
        cut = scene.frame(field + 45, 350, 20, False)
        self.assertTrue(cut["cut"])
        self.assertEqual(cut["players"][0]["id"], 4)
        self.assertFalse(scene.frame(np.zeros_like(field), 400, 21, False)["players"])

    def test_reject_ambiguous_ball(self):
        mask = np.ones((200, 400), np.uint8)
        boxes = [(45, 60, 6, 6, 0.83), (234, 45, 5, 6, 0.82)]
        self.assertIsNone(ball_observation(boxes, mask, None, 50))
        self.assertEqual(ball_observation(boxes, mask, (0, 45, 60), 50)["x"], 48)

    def test_reject_unverified_weights_before_loading(self):
        with patch("api.detection.MODEL", Path(__file__)), self.assertRaises(ValueError):
            YoloX()

    def test_network_decode_boxes_and_class_selection(self):
        raw = np.zeros((1, 8400, 85), dtype=np.float32)
        for i, cls in [(1610, 0), (1650, 32), (1700, 1)]:
            raw[0, i, 4] = 0.8
            raw[0, i, 5 + cls] = 0.9
        with patch("api.detection.file_digest") as digest, patch(
            "api.detection.MODEL", Path(__file__)
        ), patch("cv2.dnn.readNetFromONNX") as load:
            from api.detection import DIGEST
            digest.return_value.hexdigest.return_value = DIGEST
            load.return_value.forward.return_value = raw
            people, balls = YoloX().detect(np.zeros((540, 960, 3), np.uint8))
        self.assertEqual(people, [(114, 234, 12, 12, 0.72)])
        self.assertEqual(balls, [(594, 234, 12, 12, 0.72)])

    def test_out_of_sync_ledger_is_never_published(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ledger = dict(pts=[7, 8], time_base="1/25", gap_indices=[])
        (root / "frames.json").write_text(json.dumps(ledger))
        with patch("cv2.VideoCapture") as video:
            video.return_value.read.return_value = True, np.zeros((160, 240, 3), np.uint8)
            video.return_value.get.side_effect = [0, 55]
            with self.assertRaisesRegex(ValueError, "Timeline mismatch"):
                analyze(root, True)
            video.return_value.release.assert_called_once()
        self.assertFalse((root / "vision.json").exists())

    def test_same_colour_cut_drops_shirt_identity(self):
        field = np.full((180, 400, 3), [30, 120, 40], np.uint8)
        detector = Mock()
        scene = Scene(detector)
        for ms, xs in [(0, [10, 50, 90, 130, 170]), (50, [10, 210, 250, 290, 330])]:
            image = field.copy()
            for x in xs:
                image[50:80, x:x + 12] = 245
            detector.detect.return_value = [(x, 50, 12, 30, 0.9) for x in xs], []
            row = scene.frame(image, ms, ms, False)
        self.assertTrue(row["cut"])
        self.assertGreater(row["players"][0]["id"], 5)

    def test_ntsc_frame_and_nonzero_first_source_pts(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        pts = [60000 + i * 1001 for i in range(31)]
        ledger = dict(pts=pts, time_base="1/60000", gap_indices=[])
        (root / "frames.json").write_text(json.dumps(ledger))
        with patch("cv2.VideoCapture") as video:
            frame = np.zeros((180, 400, 3), np.uint8)
            video.return_value.read.side_effect = [(True, frame)] * 31 + [(False, None)]
            video.return_value.get.side_effect = [(p - pts[0]) / 60 for p in pts] + [400, 180]
            analyze(root, True)
        result = json.loads((root / "vision.json").read_text())
        self.assertEqual(result["frames"][0]["ms"], 0)
        self.assertEqual(result["frames"][-1]["ms"], 501)
        self.assertEqual(result["frames"][-1]["pts"], pts[-1])
