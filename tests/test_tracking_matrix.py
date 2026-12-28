"""Exercise the identity oracle without OpenCV, weights or private frames."""

import unittest
from importlib.util import find_spec

from tracking_matrix import CASES, evaluate, observations, sample, ticks

BY_NAME = {case.name: case for case in CASES}


def labelled(case):
    frames = []
    for pts, ms in ticks(case):
        players = []
        boxes = sample(case, ms)[2]
        shot = int(case.name == "hard_cut" and ms >= 600)
        for name, (x, y, w, h) in boxes.items():
            players.append(dict(x=x, y=y, w=w, h=h, id=(shot, name), team=None))
        frames.append(
            dict(ms=ms, pts=pts, cut=bool(shot and ms == 600), gap=False, players=players)
        )
    return frames


class TrackingMatrix(unittest.TestCase):
    @unittest.skipUnless(
        find_spec("cv2") and find_spec("numpy") and find_spec("scipy"),
        "Video dependencies missing",
    )
    def test_tracker_preserves_ids_across_variations(self):
        for case in CASES:
            with self.subTest(case=case.name):
                self.assertEqual(evaluate(case, observations(case))["failures"], [])
                self.assertEqual(evaluate(case, observations(case, offline=True))["failures"], [])

    def test_oracle_accepts_complete_tracks_and_distinct_shots(self):
        for case in CASES:
            with self.subTest(case=case.name):
                self.assertEqual(evaluate(case, labelled(case))["failures"], [])

    def test_return_after_half_a_second_requires_the_original_id(self):
        case = BY_NAME["disappearance"]
        frames = labelled(case)
        absent = [f["ms"] for f in frames if len(f["players"]) == 7]
        self.assertEqual(absent, list(range(300, 800, 50)))
        for frame in frames:
            if frame["ms"] >= 800:
                for p in frame["players"]:
                    if p["id"] == (0, "player"):
                        p["id"] = (0, "new")
        errors = evaluate(case, frames)["failures"]
        self.assertEqual(len(errors), 1)
        self.assertIn("800ms player ID", errors[0])

    def test_exchange_after_merge_fails_even_when_the_set_of_ids_is_identical(self):
        case = BY_NAME["slow_crossing"]
        frames = labelled(case)
        merged = [f["ms"] for f in frames if len(f["players"]) == 7]
        self.assertEqual(merged, list(range(400, 850, 50)))
        swap = {"official": "player", "player": "official"}
        for frame in frames:
            if frame["ms"] >= 850:
                for p in frame["players"]:
                    shot, name = p["id"]
                    p["id"] = (shot, swap.get(name, name))
        errors = evaluate(case, frames)["failures"]
        self.assertEqual(len(errors), 2)
        self.assertEqual({e.split()[1] for e in errors}, {"player", "official"})

    def test_official_and_ambiguous_shirts_cannot_receive_a_team(self):
        for case_name, actor in (("control", "official"), ("similar_kits", "player")):
            case = BY_NAME[case_name]
            frames = labelled(case)
            player = next(p for p in frames[0]["players"] if p["id"] == (0, actor))
            player["team"] = "A"
            self.assertEqual(
                evaluate(case, frames)["failures"], [f"0ms {actor} assigned an unsupported team"]
            )

    def test_cross_cut_reuse_and_invented_boxes_fail(self):
        case = BY_NAME["hard_cut"]
        frames = labelled(case)
        frames[-1]["players"][0]["id"] = frames[0]["players"][0]["id"]
        self.assertTrue(any("cross-cut" in e for e in evaluate(case, frames)["failures"]))
        case = BY_NAME["disappearance"]
        frames = labelled(case)
        frames[10]["players"] = frames[0]["players"]
        self.assertIn("500ms measured boxes changed", evaluate(case, frames)["failures"])
