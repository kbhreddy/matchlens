"""Only synthetic observations and labels belong in this test."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score_broadcast import score  # noqa: E402


class BroadcastScore(unittest.TestCase):
    def setUp(self):
        shape = dict(width=1280, height=720, time_base="1/600")
        player = dict(x=10, y=10, w=20, h=40)
        self.data = dict(**shape, state="ready", frames=[
            dict(pts=47, players=[player, player], ball=None),
            dict(pts=52, players=[], ball={"x": 20, "y": 12}),
            dict(pts=62, players=[player], ball={"x": 20, "y": 20}),
        ])
        self.labels = dict(**shape, frames=[
            dict(pts=47, players=[[20, 30]], ball=[20, 12]),
            dict(pts=52, players=[[20, 30]], ball=[20, 13]),
        ])

    def test_counts_only_labelled_frames_and_never_reuses_a_player(self):
        result = score(self.data, self.labels)
        self.assertEqual(result["players"], {"matched": 1, "predicted": 2, "labelled": 2})
        self.assertEqual(result["ball"], {"matched": 1, "predicted": 1, "labelled": 2})

    def test_ambiguous_or_misaligned_samples_fail(self):
        frame = self.labels["frames"][0]
        for override in [dict(width=900), dict(time_base="1/30"), dict(frames=[]),
                         dict(frames=[frame, frame]), dict(frames=[dict(frame, pts=49)]),
                         dict(frames=[dict(frame, ball=[-1, 0])])]:
            with self.assertRaises(ValueError):
                score(self.data, self.labels | override)
