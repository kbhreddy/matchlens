"""Restart spots after source dead-ball stoppages. No graphics dependency."""

from pathlib import Path
import unittest

from studio.restarts import find_restarts, restart_during
from tracking.idsse_events import ClipEvent
from tracking.models import BallObservation, PlayerObservation, TrackingFrame

ROOT = Path(__file__).resolve().parents[1] / "data/raw/tracking/J03WMX"


def frames(flags, period=1):
    out = []
    for i, alive in enumerate(flags):
        ball = (10.0, 0.0) if alive is False else (40.0 + i, 0.2)
        players = (PlayerObservation("t", "A", (40.0 + i, 0.5), "unknown", "p"),
                   PlayerObservation("u", "B", (60.0, 30.0), "unknown", "q"))
        out.append(TrackingFrame(i, i * 40_000, period, players, BallObservation(ball, "unknown", alive=alive)))
    return tuple(out)


def event(kind, period, us, player=None):
    return ClipEvent("e", kind, period, us, None, kind, None, player)


class RestartTests(unittest.TestCase):
    def test_spot_from_first_live_sample(self):
        seq = frames([True, False, False, True, True])
        (r,) = find_restarts(seq)
        self.assertEqual((r.start, r.index, r.spot, r.taker, r.label), (1, 3, (43.0, 0.2), None, "Restart"))
        self.assertIs(restart_during([r], 2), r)
        self.assertIsNone(restart_during([r], 3))

    def test_stoppage_without_restart_in_clip_or_flag_is_ignored(self):
        self.assertEqual(find_restarts(frames([True, False, False])), [])
        self.assertEqual(find_restarts(frames([None, None])), [])
        split = frames([False]) + tuple(f.__class__(9, 0, 2, f.players, f.ball) for f in frames([True]))
        self.assertEqual(find_restarts(split), [])

    def test_type_and_taker_only_when_event_player_is_at_the_spot(self):
        seq = frames([False, False, True])
        at = seq[2].timestamp_us
        for events, expected in [
                ((), ("Restart", None)),
                ((event("ThrowIn", 1, at, "p"),), ("Throw-in", "t")),
                ((event("ThrowIn", 1, at - 2_000_000, "p"),), ("Throw-in", "t")),
                ((event("ThrowIn", 1, at - 2_000_001, "p"),), ("Restart", None)),
                ((event("ThrowIn", 1, at + 8_000_000, "p"),), ("Throw-in", "t")),
                ((event("ThrowIn", 1, at + 8_000_001, "p"),), ("Restart", None)),
                ((event("ThrowIn", 2, at, "p"),), ("Restart", None)),
                ((event("ThrowIn", 1, at),), ("Restart", None)),          # no player
                ((event("FreeKick", 1, at, "q"),), ("Restart", None)),    # player far from the spot
                ((event("Play", 1, at, "p"),), ("Restart", None)),
                ((event("FreeKick", 1, at + 100, "q"), event("ThrowIn", 1, at + 1_000_000, "p")),
                 ("Throw-in", "t"))]:
            with self.subTest(events=events):
                (r,) = find_restarts(seq, events)
                self.assertEqual((r.label, r.taker), expected)

    @unittest.skipUnless(all((ROOT / f).is_file() for f in ("events.xml", "match.xml", "positions.xml")),
                         "Optional J03WMX event, match and position files unavailable")
    def test_first_real_throw_in(self):
        from tracking import load_koln_bayern
        from tracking.idsse_events import load_clip_events
        seq = load_koln_bayern(ROOT, half=1, start=0, seconds=30)
        (r,) = [r for r in find_restarts(seq.frames, load_clip_events(ROOT, seq))
                if seq.frames[r.index].frame_id == 10415]
        self.assertEqual((r.label, r.taker), ("Throw-in", "DFL-OBJ-0002BO"))
        self.assertLess(abs(r.spot[1]), 1.0)  # on the near touchline


if __name__ == "__main__":
    unittest.main()
