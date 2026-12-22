"""Track history must depend only on the requested sample and source records."""

import unittest
from dataclasses import replace

from tracking.models import BallObservation, PlayerObservation, TrackingFrame
from tracking.trails import trail


class TrailTests(unittest.TestCase):
    def setUp(self):
        self.frames = tuple(
            TrackingFrame(i, t, 1, (PlayerObservation("a", "home", (i, 0), "observed"),),
                          BallObservation(None, "missing"))
            for i, t in enumerate((0, 200000, 1750000, 4200000, 4300000)))

    def test_elapsed_window_inclusive_and_reversible(self):
        self.assertEqual(trail(self.frames, 3, "a"), ((1, 0), (2, 0), (3, 0)))
        self.assertEqual(trail(self.frames, 1, "a"), ((0, 0), (1, 0)))
        self.assertEqual(trail(self.frames, 4, "a"), ((2, 0), (3, 0), (4, 0)))
        self.assertEqual(trail(self.frames, 3, "a"), ((1, 0), (2, 0), (3, 0)))
        self.assertEqual(trail(self.frames, 3, "absent"), ())

    def test_missing_samples_and_identity_changes(self):
        f = self.frames[2]
        player = f.players[0]
        for replacements in [(), (replace(player, position=None, status="missing"),),
                             (replace(player, track_id="b"),), (replace(player, team_id="away"),),
                             (replace(player, player_id="new"),), (replace(player, status="estimated"),)]:
            frames = list(self.frames)
            frames[2] = replace(f, players=replacements)
            self.assertEqual(trail(frames, 4, "a"), ((3, 0), (4, 0)))
            if not replacements or replacements[0].position is None:
                self.assertEqual(trail(frames, 2, "a"), ())

    def test_period_and_gap_boundaries(self):
        frames = list(self.frames)
        frames[2] = replace(frames[2], gap_before=True)
        self.assertEqual(trail(frames, 3, "a"), ((2, 0), (3, 0)))
        frames[3] = replace(frames[3], period=2, timestamp_us=0)
        self.assertEqual(trail(frames, 3, "a"), ((3, 0),))
