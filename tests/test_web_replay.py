import json
import unittest
from dataclasses import replace

from tracking import TrackingError, TrackingSequence
from tracking.models import BallObservation, PitchDimensions, PlayerObservation, TrackingFrame
from web_replay import replay_payload


class WebReplayTests(unittest.TestCase):
    def setUp(self):
        players = (
            PlayerObservation("09", "B", (-1.25, 0), "estimated", "private-id", 0.8),
            PlayerObservation("01", None, None, "missing"),
        )
        self.frame = TrackingFrame(7, 125001, 1, players,
                                   BallObservation((101, 60), "observed", 0, alive=False))
        self.clip = TrackingSequence("private", "synthetic", "metres", PitchDimensions(100, 65),
                                     ("B", "A"), (self.frame,), match_id="private-match")

    def test_exact_public_contract(self):
        payload = replay_payload(self.clip)
        self.assertEqual(json.loads(json.dumps(payload, allow_nan=False)), payload)
        self.assertEqual(payload, {
            "schemaVersion": 1,
            "pitch": {"length": 100, "width": 65},
            "teams": ["B", "A"],
            "frames": [{
                "frameId": 7, "period": 1, "timestampUs": 125001, "gapBefore": False,
                "players": [
                    {"trackId": "09", "teamId": "B", "x": -1.25, "y": 0, "status": "estimated"},
                    {"trackId": "01", "teamId": None, "x": None, "y": None, "status": "missing"},
                ],
                "ball": {"x": 101, "y": 60, "status": "observed", "height": 0, "alive": False},
            }],
        })
        self.assertIs(payload["frames"][0]["ball"]["alive"], False)

    def test_gap_and_period_reset(self):
        gap = replace(self.frame, frame_id=10, timestamp_us=247000, gap_before=True,
                      ball=BallObservation(None, "missing"))
        restart = replace(self.frame, frame_id=0, period=2, timestamp_us=0,
                          ball=BallObservation((0, 0), "synthetic", 1.5, alive=True))
        frames = replay_payload(replace(self.clip, frames=(self.frame, gap, restart)))["frames"]
        self.assertEqual([(f["frameId"], f["period"], f["timestampUs"], f["gapBefore"])
                          for f in frames], [(7, 1, 125001, False), (10, 1, 247000, True),
                                             (0, 2, 0, False)])
        self.assertEqual(frames[1]["ball"], {"x": None, "y": None, "height": None,
                                             "alive": None, "status": "missing"})
        self.assertIs(frames[2]["ball"]["alive"], True)
        self.assertEqual(frames[2]["ball"]["height"], 1.5)

    def test_rejects_invalid_clip(self):
        bad = replace(self.frame, ball=BallObservation((float("nan"), 0), "observed"))
        with self.assertRaises(TrackingError):
            replay_payload(replace(self.clip, frames=(bad,)))
