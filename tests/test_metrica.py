"""Fabricated CSV pairs only. No provider download required."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tracking import TrackingError, load_metrica


class MetricaTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.paths = [Path(directory.name) / f"{side}.csv" for side in ("Home", "Away")]
        self.rows = ("1,1,0.04,0,1,0.5,0.5\n"
                     "1,2,0.08,NaN,NaN,NaN,NaN\n"
                     "1,4,0.16,-0.1,0.5,0,0\n"
                     "2,1,0.04,1,1,1,1\n")
        for path in self.paths:
            path.write_text(f",,,{path.stem},,,\n,,,7,,,\n"
                            "Period,Frame,Time [s],Player7,,Ball,\n" + self.rows)

    def test_merge_players_and_ball(self):
        seq = load_metrica(*self.paths)
        a, b, c, d = seq.frames
        self.assertEqual(a.timestamp_us, 40000)
        self.assertEqual(a.ball.position, (52.5, 34))
        self.assertEqual([p.track_id for p in a.players], ["Home:Player7", "Away:Player7"])
        self.assertEqual(a.players[0].position, (0, 68))
        self.assertEqual(a.players[0].status, "unknown")
        self.assertIsNone(a.players[0].player_id)
        self.assertIsNone(a.ball.confidence)
        self.assertEqual(b.players[1].status, "missing")
        self.assertIsNone(b.ball.position)
        self.assertEqual(c.ball.position, (0, 0))
        self.assertEqual(c.players[1].position, (-10.5, 34))
        self.assertTrue(c.gap_before)
        self.assertFalse(d.gap_before)

    def test_bounded_window(self):
        seq = load_metrica(*self.paths, start=1, limit=2)
        self.assertEqual([f.frame_id for f in seq.frames], [2, 4])
        for kwargs in [dict(start=-1), dict(start=4), dict(limit=0), dict(limit=True)]:
            with self.assertRaises(TrackingError):
                load_metrica(*self.paths, **kwargs)

    def test_reject_corrupt_pair(self):
        away = self.paths[1]
        original = away.read_text()
        for old, new in [("Away", "Home"), ("Player7", "Player8"), ("0.04", "0.05"),
                         ("1,1,0.04", "1,2,0.04"), ("1,1,0.04", "2,1,0.04"),
                         ("NaN,NaN", "0,NaN"), ("0.5,0.5", "0.5,0.6"),
                         ("0.5,0.5", "NaN,NaN"), ("0.5,0.5", "1"),
                         ("0.04", "bad"), ("2,1,0.04,1,1,1,1\n", "")]:
            with self.subTest(old=old, new=new):
                away.write_text(original.replace(old, new, 1))
                with self.assertRaises(TrackingError):
                    load_metrica(*self.paths)
