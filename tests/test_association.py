"""Tracker invariants on measured boxes only."""

import unittest
from importlib.util import find_spec

if find_spec("cv2") and find_spec("numpy") and find_spec("scipy"):
    import numpy as np

    from api.association import assign, stitch
    from api.detection import Tracks
else:
    raise unittest.SkipTest("Video dependencies missing")


def box(x: int, team: str | None = "A") -> dict:
    return dict(x=x, y=10, w=16, h=40, score=0.8, team=team)


class AssociationTests(unittest.TestCase):
    def test_global_cost_beats_cheapest_pair_and_allows_unmatched(self):
        pairs = assign(np.array([[0.1, 0.4], [0.3, 1.3], [2, 2]]))
        self.assertEqual(set(pairs), {(0, 1), (1, 0)})

    def test_camera_zoom_and_temporary_team_error_preserve_measurement(self):
        t = Tracks()
        a = box(10)
        b = dict(box(92, "B"), y=12, h=48, w=19)
        orig = b.copy()
        appearance = np.array([1.0, 0.0])
        t.update([a], 0, [appearance])
        t.update([b], 50, [appearance], np.array([[1.2, 0.0, 80.0], [0.0, 1.2, 0.0]]))
        self.assertEqual(b, dict(orig, id=a["id"]))

    def test_inactive_memory_needs_appearance_and_expires(self):
        t = Tracks()
        feature = np.array([1.0, 0.0])
        ids = []
        for ms in (0, 50, 100, 1100, 3400):
            p = box(10)
            t.update([p], ms, [feature])
            ids.append(p["id"])
        self.assertEqual(ids, [1, 1, 1, 1, 2])

    def test_stitch_disjoint_only_with_agreeing_evidence(self):
        for start, same, expected in [(800, True, 1), (100, True, 2), (800, False, 2)]:
            with self.subTest(start=start, same=same):
                runs = {}
                for track, first in [(1, 0), (2, start)]:
                    hist = np.array([1.0, 0.0] if track == 1 or same else [0.0, 1.0])
                    runs[track] = [
                        (first + dt, 30.0, 40.0, 40.0, hist, dict(box(22), id=track))
                        for dt in (0, 50, 100)
                    ]
                stitch(runs)
                self.assertEqual(runs[2][-1][-1]["id"], expected)

    def test_merged_edge_does_not_set_the_scale_of_a_whole_tracklet(self):
        runs = {}
        for track, start in [(1, 0), (2, 650)]:
            runs[track] = []
            for dt in range(0, 260, 40):
                h = 80 if track == 2 and dt == 0 else 40
                measured = dict(box(22), h=h, id=track)
                runs[track].append((start + dt, 30.0, 40.0, h, np.array([0.0, 1.0]), measured))
        stitch(runs)
        self.assertEqual(runs[2][-1][-1]["id"], 1)
        self.assertEqual(runs[2][0][-1]["h"], 80)

    def test_weak_assignment_uses_distinct_observations_and_rejects_ties(self):
        from api.vision_worker import recover

        def trial(xs):
            pair = [dict(box(x), id=i) for i, x in enumerate([30, 50], 1)]
            other = dict(box(180), id=3)
            frames: list[dict] = [
                dict(ms=ms, gap=False, cut=False, players=people)
                for ms, people in [(0, pair), (40, [other]), (80, pair)]
            ]
            candidates = [dict(box(x), score=0.18) for x in xs]
            recover(frames, [[], candidates, []])
            self.assertTrue(all("id" not in p for p in candidates))
            return {p["id"]: p["x"] for p in frames[1]["players"] if p.get("recovered")}

        self.assertEqual(trial([51, 29]), {1: 29, 2: 51})
        self.assertEqual(trial([40]), {})
        self.assertEqual(trial([30, 31]), {})

    def test_missing_track_does_not_steal_a_single_ambiguous_measurement(self):
        t = Tracks()
        feat = np.array([1.0, 0.0])
        first = [box(10), box(24)]
        t.update(first, 0, [feat, feat])
        t.update([box(24)], 40, [feat])
        merged = box(13, None)
        t.update([merged], 80, [feat])
        self.assertEqual(merged["id"], first[1]["id"])
        separate = [box(10), box(24)]
        t.update(separate, 120, [feat, feat])
        self.assertEqual([q["id"] for q in separate], [1, 2])

    def test_established_shirt_survives_a_rival_at_the_same_position(self):
        t = Tracks()
        a, b = np.array([1.0, 0.0]), np.array([0.0, 1.0])
        for ms in (0, 40, 80, 120):
            t.update([box(20)], ms, [a])
        rival = box(20, "B")
        t.update([rival], 160, [b])
        self.assertNotEqual(rival["id"], 1)
        back = box(20)
        t.update([back], 200, [a])
        self.assertEqual(back["id"], 1)

    def test_nearby_opponent_requires_two_sided_independent_support(self):
        from api.vision_worker import recover

        def attempt(end):
            a = dict(box(30), id=1)
            b = dict(box(44, "B"), id=2)
            frames: list[dict] = [
                dict(ms=ms, players=ps, cut=False, gap=False)
                for ms, ps in [(0, [a, b]), (50, [b]), (100, [a, b] if end else [a])]
            ]
            recover(frames, [[], [dict(box(30), score=0.19)], []])
            return [p["id"] for p in frames[1]["players"]]

        self.assertEqual(attempt(False), [2])
        self.assertEqual(attempt(True), [2, 1])

    def test_camera_aligned_formation_is_not_a_cut(self):
        from api.vision_worker import changed_view

        first = [dict(box(20 + 80 * i), y=20 + 60 * i) for i in range(5)]
        second = [dict(p, x=p["x"] + 50, y=p["y"] + 30) for p in first]
        t = Tracks()
        t.update(first, 0)
        transform = np.array([[1.0, 0.0, 50.0], [0.0, 1.0, 30.0]])
        self.assertFalse(changed_view(first, second, None, None, (360, 640), t, 40, transform))
        self.assertTrue(changed_view(first, second, None, None, (360, 640), t, 40))

    def test_opposing_sustained_team_evidence_blocks_same_appearance_link(self):
        hist = np.array([1.0, 0.0])
        runs = {
            i: [(time + dt, 30, 40, 40, hist, dict(box(22, team), id=i)) for dt in (0, 50, 100)]
            for i, team, time in [(1, "A", 0), (2, "B", 900)]
        }
        stitch(runs)
        self.assertEqual(runs[2][0][-1]["id"], 2)

    def test_edge_histogram_clips_instead_of_wrapping(self):
        from api.association import torso

        frame = np.zeros((80, 120, 3), np.uint8)
        frame[:, :50, 2] = 255
        hist = torso(frame, dict(x=-10.5, y=5, w=40, h=80))
        self.assertIsNotNone(hist)
        np.testing.assert_equal(hist, torso(frame, box(10)))
        self.assertIsNone(torso(frame, box(-40)))

    def test_stitched_boundary_does_not_authorize_weak_measurements(self):
        from api.vision_worker import recover

        hist = np.array([1.0, 0.0])
        runs = {
            i: [(time + dt, 30, 40, 40, hist, dict(box(22), id=i)) for dt in (0, 50, 100)]
            for i, time in [(1, 0), (2, 200)]
        }
        boundaries = stitch(runs)
        self.assertEqual(runs[2][0][-1]["id"], 1)
        frames: list[dict] = [
            dict(ms=t, players=[p], gap=False, cut=False)
            for t, p in [(100, runs[1][-1][-1]), (150, dict(box(160), id=3)), (200, runs[2][0][-1])]
        ]
        recover(frames, [[], [dict(box(22), score=0.2)], []], boundaries)
        self.assertEqual(len(frames[1]["players"]), 1)

    def test_weak_stage_compensates_nonlinear_pan_without_warping_output(self):
        from api.vision_worker import recover

        frames: list[dict] = [
            dict(ms=t, players=[p], cut=False, gap=False)
            for t, p in [
                (0, dict(box(20), id=1)),
                (40, dict(box(180), id=2)),
                (80, dict(box(80), id=1)),
            ]
        ]
        weak = dict(box(65), score=0.19, color="#abcdef")
        transforms = {
            t: np.array([[1.0, 0, -x], [0, 1.0, 0]])
            for t, x in [(0, 0), (40, 45), (80, 60)]
        }
        recover(frames, [[], [weak], []], transforms=transforms)
        self.assertEqual(frames[1]["players"][1], dict(
            box(65, None), score=0.19, id=1, recovered=True
        ))
        self.assertEqual(weak["color"], "#abcdef")

    def test_neutral_merge_does_not_replace_confirmed_shirt_template(self):
        t = Tracks()
        a, b = np.array([1.0, 0.0]), np.array([0.0, 1.0])
        for ms in range(0, 240, 40):
            t.update([box(40)], ms, [a])
        for ms in range(240, 480, 40):
            t.update([box(40, None)], ms, [b])
        original, opponent = box(55), box(40, None)
        t.update([opponent, original], 480, [b, a])
        self.assertEqual(original["id"], 1)
        self.assertNotEqual(opponent["id"], 1)
