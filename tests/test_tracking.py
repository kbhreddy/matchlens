import json
import unittest
from dataclasses import replace, FrozenInstanceError
from pathlib import Path
from tempfile import TemporaryDirectory

from tracking import load_synthetic, validate_sequence, TrackingError
from tracking.models import (BallObservation, PitchDimensions, PlayerObservation,
                             TrackingFrame, TrackingSequence)


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.player = PlayerObservation("t", "A", (0, 0), "observed", "id", 0)
        self.frame = TrackingFrame(1, 100, 1, (self.player,), BallObservation(None, "missing"))
        self.seq = TrackingSequence("test", "test", "metres", PitchDimensions(105, 68),
                                    ("A", "B"), (self.frame,))

    def test_demo(self):
        path = Path(__file__).resolve().parents[1] / "examples/tracking/demo.json"
        demo = load_synthetic(path)
        self.assertEqual(demo, load_synthetic(path))
        self.assertEqual(demo.source, "synthetic")
        self.assertEqual(len(demo.frames), 375)
        self.assertEqual(demo.frames[-1].timestamp_us, 14960000)
        self.assertTrue(all(len(f.players) == 22 for f in demo.frames))
        self.assertEqual(demo.frames[0].players[0].status, "synthetic")
        self.assertIsNone(demo.frames[304].ball.position)
        self.assertEqual(demo.frames[200].players[17].status, "missing")
        with self.assertRaises(FrozenInstanceError):
            demo.frames[0].ball.position = None

    def test_json_contract(self):
        doc = dict(tracking_version="1.0.0", source="synthetic", sequence_id="test",
                   teams=["A"], tracks={"t": "A"}, pitch_m=[105, 68], sample_rate_hz=None,
                   frames=[dict(frame_id=1, timestamp_us=0, period=1, players={"t": None},
                                ball=[0, 0], gap_before=False)])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.json"
            path.write_text(json.dumps(doc))
            self.assertEqual(load_synthetic(path).frames[0].ball.position, (0, 0))
            for bad in [dict(doc, source="real"), dict(doc, tracking_version="2"),
                        dict(doc, tracks={}), dict(doc, frames=[]), dict(doc, extra=True)]:
                path.write_text(json.dumps(bad))
                with self.assertRaises(TrackingError):
                    load_synthetic(path)
            path.write_text('{"t": 1, "t": 2}')
            with self.assertRaisesRegex(TrackingError, "Duplicate"):
                load_synthetic(path)

    def check_frames(self, *frames):
        validate_sequence(replace(self.seq, frames=frames))

    def test_irregular_timing_and_period_reset(self):
        f = self.frame
        self.check_frames(f, replace(f, frame_id=2, timestamp_us=125),
                          replace(f, frame_id=4, timestamp_us=370, gap_before=True),
                          replace(f, period=2, timestamp_us=0))
        for change in [dict(frame_id=1, timestamp_us=110), dict(frame_id=2),
                       dict(frame_id=3, timestamp_us=99), dict(timestamp_us=True),
                       dict(period=0), dict(period=1.5)]:
            with self.assertRaises(TrackingError):
                self.check_frames(f, replace(f, **change))
        with self.assertRaises(TrackingError):
            self.check_frames(replace(f, period=2), f)

    def test_identity_consistency(self):
        p, f = self.player, self.frame
        for players in [(p, p), (p, replace(p, track_id="new")), (replace(p, team_id="B"),),
                        (replace(p, player_id="other"),), (replace(p, team_id="C"),),
                        (replace(p, track_id="new", team_id="B"),)]:
            with self.assertRaises(TrackingError):
                self.check_frames(f, replace(f, players=players, frame_id=2, timestamp_us=200))

    def test_observation_status_and_valid_zero(self):
        for status in ("observed", "estimated", "interpolated", "synthetic", "unknown"):
            self.check_frames(replace(self.frame, ball=BallObservation((0, 0), status, 0, 0)))
        for alive in (None, True, False):
            self.check_frames(replace(self.frame, ball=BallObservation((0, 0), "unknown", alive=alive)))
        for bad in [BallObservation(None, "observed"), BallObservation((0, 0), "missing"),
                    BallObservation(None, "missing", 1), BallObservation((0, 0), "invalid"),
                    BallObservation((0, 0), "unknown", alive="0"), BallObservation((0, 0), "unknown", alive=1)]:
            with self.assertRaises(TrackingError):
                self.check_frames(replace(self.frame, ball=bad))
        for change in [dict(position=(1,)), dict(position=(0, None)), dict(confidence=1.1),
                       dict(position=(float("nan"), 2)), dict(confidence=True)]:
            with self.assertRaises(TrackingError):
                self.check_frames(replace(self.frame, players=(replace(self.player, **change),)))
