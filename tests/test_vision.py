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
from api.player_detector import SplitDetector  # noqa: E402
from api.vision_worker import Scene, analyze, attach_lying, ball_observation, observe  # noqa: E402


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

    def test_kit_order_follows_colour_instead_of_frequency_or_detector_order(self):
        blue, red = [190, 140, 120], [70, 85, 160]
        for samples in ([blue] * 3 + [red] * 5, [red] * 3 + [blue] * 5):
            kits = Kits()
            kits.classify(samples)
            self.assertEqual(kits.classify([blue, red, [145] * 3]), ["A", "B", None])

    def test_dim_yellow_and_shadowed_kits_have_distinct_hues(self):
        kits = Kits()
        kits.classify([[190, 140, 120], [70, 85, 160]] * 3)
        self.assertEqual(
            kits.classify([[73, 151, 150], [138, 120, 109], [115, 128, 168]]),
            [None, "A", "B"],
        )

    def test_repeated_body_box_is_dropped_by_the_split_pipeline_without_a_new_track(self):
        def run(split):
            people, balls = Mock(), Mock()
            balls.detect.return_value = [], []
            detector = SplitDetector(people, balls)
            if not split:
                detector = Mock(detect=detector.detect)
            scene, rows = Scene(detector), []
            for i in range(4):
                image = np.full((360, 640, 3), [30, 120, 40], np.uint8)
                boxes = []
                for n, colour in enumerate([[190, 140, 120], [70, 85, 160]] * 3):
                    x = 40 + 90 * n
                    image[110:200, x + 4 : x + 36] = colour
                    boxes.append((x, 100, 40, 100, 0.9))
                if i == 2:
                    boxes.append((42, 125, 36, 75, 0.95))  # same feet, legs and shorts
                people.detect.return_value = boxes, []
                rows.append(scene.frame(image, i * 40, i * 40, False)["players"])
            return rows

        self.assertEqual([len(row) for row in run(False)], [6, 6, 7, 6])
        rows = run(True)
        self.assertEqual([len(row) for row in rows], [6] * 4)
        self.assertEqual(rows[2][0]["h"], 100)
        self.assertEqual(len({tuple(p["id"] for p in row) for row in rows}), 1)

    @staticmethod
    def _fallen(standing, wide, weak=None):
        """Standing players 100 px tall plus one horizontal strong or reserve box."""
        detector = Mock()
        image = np.full((360, 640, 3), [30, 120, 40], np.uint8)
        boxes = []
        for n, colour in enumerate(([[190, 140, 120], [70, 85, 160]] * 3)[:standing]):
            x = 20 + 70 * n
            image[60:150, x + 4 : x + 36] = colour
            boxes.append((x, 50, 40, 100, 0.9))
        image[260:300, 310:390] = [70, 85, 160]
        detector.detect.return_value = boxes + [(*wide, 0.55)], []
        scene = Scene(detector)
        with patch.object(scene.camera, "update", wraps=scene.camera.update) as motion, \
             patch.object(scene.tracks, "update", wraps=scene.tracks.update) as tracks:
            frame = scene.frame(image, 0, 0, False)
        for seen in (motion.call_args.args[1], tracks.call_args.args[0]):
            assert all(p["w"] < p["h"] for p in seen), "lying box reached association"
        return frame

    def test_fallen_player_is_kept_outside_the_upright_association(self):
        frame = self._fallen(6, (300, 260, 100, 45))
        self.assertEqual(len(frame["players"]), 6)
        (lying,) = frame["lying"]
        self.assertEqual([lying[k] for k in ("x", "y", "w", "h")], [300, 260, 100, 45])
        self.assertEqual([lying[k] for k in ("team", "shirt", "pitch")], [None] * 3)

    def test_wide_box_needs_a_body_length_and_a_wide_view(self):
        # Too long or too short to be one of these players lying down.
        self.assertEqual(self._fallen(6, (300, 260, 200, 60))["lying"], [])
        self.assertEqual(self._fallen(6, (300, 260, 40, 20))["lying"], [])
        # A close-up has too few standing players to judge body length.
        self.assertEqual(self._fallen(3, (300, 260, 100, 45))["lying"], [])

    @staticmethod
    def _attach(rows, cut=(), gap=(), by_box=False):
        """Each row is (upright, lying). Upright boxes are (id, x, y, w, h).

        by_box returns {box: id} per frame, so physical players can be compared.
        """
        def box(x, y, w, h, **extra):
            return dict(x=x, y=y, w=w, h=h, **extra)

        frames = [
            dict(cut=i in cut, gap=i in gap, players=[box(*b[1:], id=b[0]) for b in up],
                 lying=[box(*b) for b in low])
            for i, (up, low) in enumerate(rows)
        ]
        attach_lying(frames)
        assert all("lying" not in f for f in frames)
        for f in frames:
            ids = [p["id"] for p in f["players"]]
            assert len(ids) == len(set(ids)), "one ID per frame"
        if by_box:
            return [{(p["x"], p["y"], p["w"], p["h"]): p["id"] for p in f["players"]}
                    for f in frames]
        return [[p["id"] for p in f["players"]] for f in frames]

    def test_lying_box_continues_the_one_track_it_overlaps(self):
        stand, low = (7, 100, 100, 60, 80), (90, 130, 100, 50)
        self.assertEqual(self._attach([([stand], []), ([], [low]), ([], [low])]), [[7]] * 3)
        # Evidence after the fall counts the same way.
        self.assertEqual(self._attach([([], [low]), ([stand], [])]), [[7], [7]])
        # Standing up under a different ID is not rewritten.
        rows = [([stand], []), ([], [low]), ([(9, *stand[1:])], [])]
        self.assertEqual(self._attach(rows), [[7], [7], [9]])

    def test_lying_box_gets_its_own_id_without_unambiguous_evidence(self):
        stand, low = (7, 100, 100, 60, 80), (90, 130, 100, 50)
        other = (8, 120, 100, 60, 80)
        # Two candidates, a camera cut, no overlap, or the person is still standing.
        self.assertEqual(self._attach([([stand, other], []), ([], [low])])[1], [9])
        self.assertEqual(self._attach([([stand], []), ([], [low])], cut={1})[1], [8])
        self.assertEqual(self._attach([([stand], []), ([], [(400, 130, 100, 50)])])[1], [8])
        self.assertEqual(self._attach([([stand], []), ([stand], [low])])[1], [7, 8])

    def test_player_cut_off_by_the_frame_edge_is_not_a_lying_player(self):
        # Head and shoulders at the bottom, or half a body at a side, look wide.
        for box in ((300, 315, 100, 45), (0, 260, 100, 45), (540, 260, 100, 45)):
            self.assertEqual(self._fallen(6, box)["lying"], [], box)

    def test_ambiguous_lying_links_do_not_depend_on_list_order(self):
        stand, one = (7, 100, 100, 100, 80), (100, 130, 100, 50)
        left, right = (60, 130, 100, 50), (140, 130, 100, 50)
        # One upright box beside two lying boxes identifies neither.
        for pair in ([left, right], [right, left]):
            self.assertEqual(sorted(self._attach([([stand], []), ([], pair)])[1]), [8, 9])
        # A lying box that splits in two does not hand its ID to either.
        rows = self._attach([([stand], []), ([], [one]), ([], [left, right])])
        self.assertEqual(rows[:2], [[7], [7]])
        self.assertEqual(sorted(rows[2]), [8, 9])

    def test_competing_claims_for_one_id_do_not_depend_on_list_order(self):
        stand, later = (7, 100, 100, 60, 80), (7, 180, 100, 60, 80)
        a, b = (90, 130, 100, 50), (150, 130, 100, 50)
        one, two = (
            self._attach([([stand], []), ([], pair), ([later], [])], by_box=True)
            for pair in ([a, b], [b, a])
        )
        self.assertEqual(one, two)
        # A overlaps 7 before and B overlaps 7 after, equally well. Neither takes it.
        self.assertEqual(sorted(one[1].values()), [8, 9])
        self.assertEqual([list(row.values()) for row in (one[0], one[2])], [[7], [7]])

    def test_claims_that_share_only_some_frames_still_compete(self):
        stand, later = (7, 100, 100, 60, 80), (7, 180, 100, 60, 80)
        a, b = (90, 130, 100, 50), (150, 130, 100, 50)
        rows = self._attach(
            [([stand], []), ([], [a]), ([], [a, b]), ([], [b]), ([later], [])], by_box=True
        )
        self.assertEqual(rows[1:4], [{a: 8}, {a: 8, b: 9}, {b: 9}])

    def test_unambiguous_joins_survive_competing_claim_resolution(self):
        stand, low = (7, 100, 100, 60, 80), (90, 130, 100, 50)
        # The same player falls, stands and falls again: the claims share no frame.
        rows = [([stand], []), ([], [low]), ([stand], []), ([], [low])]
        self.assertEqual(self._attach(rows), [[7]] * 4)
        # Two players falling apart from each other each keep their own ID.
        far, far_low = (8, 400, 100, 60, 80), (390, 130, 100, 50)
        for pair in ([low, far_low], [far_low, low]):
            row = self._attach([([stand, far], []), ([], pair)], by_box=True)[1]
            self.assertEqual(row, {low: 7, far_low: 8})
        # Nothing carries over a cut or a source gap.
        for break_ in ({"cut": {1}}, {"gap": {1}}):
            self.assertEqual(self._attach([([stand], []), ([], [low])], **break_)[1], [8])

    def test_box_at_any_frame_edge_is_not_a_lying_player(self):
        # The margin is 3.6 px on this 640 x 360 image.
        cut_off = ((300, 0, 100, 45), (300, 3, 100, 45), (3, 260, 100, 45),
                   (537, 260, 100, 45), (300, 312, 100, 45))
        inside = ((300, 4, 100, 45), (4, 260, 100, 45), (536, 260, 100, 45),
                  (300, 311, 100, 45), (300, 160, 100, 45))
        for box in cut_off:
            self.assertEqual(self._fallen(6, box)["lying"], [], box)
        for box in inside:
            self.assertEqual(len(self._fallen(6, box)["lying"]), 1, box)

    def test_wide_reserve_box_is_not_promoted(self):
        image = np.full((360, 640, 3), [30, 120, 40], np.uint8)
        standing = [(20 + 70 * n, 50, 40, 100, 0.9) for n in range(6)]
        fallen = (300, 260, 100, 45, 0.2)
        mask = np.ones(image.shape[:2], np.uint8)
        players, _, _ = observe(image, [*standing, fallen], mask, Kits(), None, weak=True)
        self.assertEqual(len(players), 6)

    def test_alternate_shirt_needs_continuous_evidence_and_never_assigns_a_role(self):
        detector = Mock()
        scene = Scene(detector)
        blue, red = [190, 140, 120], [70, 85, 160]
        orange, yellow = [18, 114, 239], [40, 220, 225]

        def frame(ms, colour, gap=False):
            image = np.full((180, 440, 3), [30, 120, 40], np.uint8)
            boxes = []
            for i, sample in enumerate([blue, red] * 3 + [yellow, colour]):
                x = 20 + 50 * i
                boxes.append((x, 50, 20, 40, 0.9))
                if sample:
                    image[58:70, x + 4:x + 16] = sample
            detector.detect.return_value = boxes, []
            return scene.frame(image, ms, ms, gap)["players"]

        first = frame(0, orange)
        self.assertNotIn("color", first[-1])
        frame(50, [15, 111, 236])
        players = frame(100, [20, 116, 241])
        self.assertEqual([p.get("color") for p in players], [None] * 6 + ["#e1dc28", "#ef7212"])
        self.assertEqual([p["team"] for p in players], ["A", "B"] * 3 + [None, None])
        self.assertEqual(scene.kits.palette(), {"A": "#788cbe", "B": "#a05546"})
        self.assertEqual(frame(150, [15, 110, 230])[-1]["color"], "#ef7212")
        self.assertNotIn("color", frame(200, None)[-1])
        self.assertNotIn("color", frame(250, orange)[-1])
        self.assertNotIn("color", frame(300, orange, gap=True)[-1])
        self.assertNotIn("color", frame(350, orange)[-1])

    def test_tiny_detection_keeps_its_box_without_a_shirt_reading(self):
        detector = Mock()
        detector.detect.return_value = [(5, 10, 1, 1, 0.8)], []
        image = np.full((64, 100, 3), [30, 120, 40], np.uint8)
        player = Scene(detector).frame(image, 0, 0, False)["players"][0]
        self.assertEqual([player[k] for k in ("x", "y", "w", "h", "team")], [5, 10, 1, 1, None])

    def test_achromatic_alt_requires_sustained_distinct_readings(self):
        kits = Kits()
        kits.classify([[190, 140, 120], [70, 85, 160]] * 3)
        for i in range(8):
            player = {"team": None, "id": 3}
            kits.confirm_colours([player], [np.array([235., 233., 235.])])
            if i < 7:
                self.assertNotIn("color", player)
        self.assertEqual(player.get("color"), "#ebe9eb")

    def test_dark_and_bright_kits_survive_olive_pitch_and_similar_group_hue(self):
        detector = Mock()
        scene = Scene(detector)
        image = np.full((180, 500, 3), [10, 120, 95], np.uint8)
        colours = [[190, 140, 120], [70, 85, 160]] * 3
        colours.extend([[80, 115, 220], [47, 44, 42], [85, 223, 214]])
        boxes = []
        for i, colour in enumerate(colours):
            x = 20 + 50 * i
            boxes.append((x, 50, 20, 40, 0.9))
            image[58:70, x + 4:x + 16] = colour
        detector.detect.return_value = boxes, []
        for ms in range(0, 300, 50):
            scene.frame(image, ms, ms, False)
        players = scene.frame(image, 300, 300, False)["players"]
        self.assertEqual([p.get("color") for p in players[-3:]], ["#dc7350", "#2a2c2f", "#d6df55"])
        self.assertEqual([p["team"] for p in players[-3:]], ["B", None, None])
        image[58:70, 324:336] = [78, 106, 189]
        self.assertEqual(scene.frame(image, 350, 350, False)["players"][-3]["color"], "#dc7350")
        image[58:70, 324:336] = [70, 85, 160]
        self.assertNotIn("color", scene.frame(image, 400, 400, False)["players"][-3])

    def test_clip_palette_survives_cuts_and_excludes_grass_and_officials(self):
        detector = Mock()
        scene = Scene(detector)
        blue, red, yellow = [190, 140, 120], [70, 85, 160], [40, 220, 225]
        for ms, grass, colours, expected in [
            (0, [30, 120, 40], [blue, red] * 3 + [yellow], ["A", "B"] * 3 + [None]),
            (50, [80, 185, 95], [red, blue, yellow, None], ["B", "A", None, None]),
            (100, [80, 185, 95], [blue], ["A"]),
        ]:
            image = np.full((180, 400, 3), grass, np.uint8)
            boxes = []
            for i, colour in enumerate(colours):
                x = 20 + 50 * i
                boxes.append((x, 50, 20, 40, 0.9))
                if colour:
                    # A narrow torso against grass occupies a third of the crop.
                    image[58:74, x + 8:x + 12] = colour
            detector.detect.return_value = boxes, []
            row = scene.frame(image, ms, ms, ms == 100)
            self.assertEqual([p["team"] for p in row["players"]], expected)
            self.assertEqual(row["cut"], ms == 50)

    def test_measured_pitch_at_hue_limits_is_never_shirt_evidence(self):
        for hue in (30, 31, 32, 91, 94, 95):
            pitch = cv.cvtColor(np.full((24, 24, 3), [hue, 200, 175], np.uint8), cv.COLOR_HSV2BGR)
            measured = Kits.pitch_hue(pitch, np.ones((24, 24), np.uint8))
            self.assertEqual(measured, hue)
            sample, reliable = Kits.sample(pitch, measured)
            self.assertIsNone(sample)
            self.assertFalse(reliable)

    def test_green_shirt_distinct_from_pitch_can_form_a_kit_group(self):
        detector = Mock()
        image = np.full((180, 400, 3), [30, 120, 40], np.uint8)
        boxes = []
        for i, colour in enumerate([[100, 180, 15], [30, 35, 200]] * 3 + [None]):
            x = 20 + 50 * i
            boxes.append((x, 50, 20, 40, 0.9))
            if colour:
                image[58:74, x + 8:x + 12] = colour
        detector.detect.return_value = boxes, []
        row = Scene(detector).frame(image, 0, 0, False)
        self.assertEqual([p["team"] for p in row["players"]], ["A", "B"] * 3 + [None])

    def test_weak_kit_needs_recent_matching_shirts_on_continuous_track(self):
        detector = Mock()
        scene = Scene(detector)
        blue, red = [190, 140, 120], [70, 85, 160]

        def frame(ms, colour, width, gap=False):
            image = np.full((180, 400, 3), [30, 120, 40], np.uint8)
            boxes = []
            for i, kit in enumerate([blue, red] * 3 + [colour]):
                x = 20 + 50 * i
                if kit:
                    boxes.append((x, 50, 20, 40, 0.9))
                    start = x + 10 - (width // 2 if i == 6 else 6)
                    image[58:74, start:start + (width if i == 6 else 12)] = kit
            detector.detect.return_value = boxes, []
            row = scene.frame(image, ms, ms, gap)
            return [p["team"] for p in row["players"] if p["x"] == 320]

        self.assertEqual(frame(0, blue, 2), [None])
        self.assertEqual(frame(50, blue, 12), ["A"])
        self.assertEqual(frame(100, blue, 12), ["A"])
        self.assertEqual(frame(150, blue, 2), ["A"])
        self.assertEqual(frame(200, red, 2), [None])
        self.assertEqual(frame(250, blue, 2), [None])
        self.assertEqual(frame(300, blue, 12), ["A"])
        self.assertEqual(frame(350, blue, 12), ["A"])
        self.assertEqual(frame(400, None, 0), [])
        self.assertEqual(frame(450, blue, 2), [None])
        self.assertEqual(frame(500, blue, 12), ["A"])
        self.assertEqual(frame(550, blue, 12), ["A"])
        self.assertEqual(frame(600, blue, 2, gap=True), [None])
        self.assertEqual(frame(650, blue, 12), ["A"])
        self.assertEqual(frame(700, blue, 12), ["A"])
        self.assertEqual(frame(800, blue, 2), ["A"])
        self.assertEqual(frame(900, blue, 2), [None])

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

    def test_parallel_players_keep_both_ids_regardless_of_detection_order(self):
        for step in (7, 8):
            for reverse in (False, True):
                tracks = Tracks()
                for n in range(3):
                    people = [dict(x=x + n * step, y=30, w=14, h=40, team="A")
                              for x in (20, 32)]
                    tracks.update(people[::-1] if reverse and n else people, 50 * n)
                    self.assertEqual([p["id"] for p in people], [1, 2])

    def test_sudden_colour_change_is_a_cut_without_any_people(self):
        def cuts(frames):
            detector = Mock()
            detector.detect.return_value = [], []
            scene = Scene(detector)
            return [scene.frame(f, i * 40, i, False)["cut"] for i, f in enumerate(frames)]

        green = np.full((180, 320, 3), (30, 120, 40), np.uint8)
        stand = green.copy()
        stand[:60] = (150, 60, 40)
        # One frame changes a third of the colours, below the old brightness rule.
        self.assertEqual(cuts([green] * 6 + [stand] * 2), [False] * 6 + [True, False])
        # A fade reaches the same picture gradually.
        fade = [cv.addWeighted(stand, i / 20, green, 1 - i / 20, 0) for i in range(21)]
        self.assertFalse(any(cuts([green] * 6 + fade)))
        # A large object jumping changes pixels, not the colour mix.
        left, right = green.copy(), green.copy()
        left[:, :53], right[:, -53:] = (170, 60, 40), (170, 60, 40)
        self.assertFalse(any(cuts([left] * 6 + [right] * 2)))

        # Amid steady motion, a similar change is not sudden.
        busy = [left, right] * 4
        jolt = right.copy()
        jolt[-60:] = (150, 60, 40)
        self.assertFalse(any(cuts(busy + [jolt])))

    def test_consensus_pan_is_not_a_scene_cut(self):
        field = np.full((240, 640, 3), [30, 120, 40], np.uint8)
        detector = Mock()
        scene = Scene(detector)
        for ms, shift in [(0, 0), (50, 42), (100, 84)]:
            boxes = [(20 + 91 * i + shift, 50 + i * 8, 14, 40, 0.9) for i in range(6)]
            detector.detect.return_value = boxes, []
            row = scene.frame(field, ms, ms, False)
            self.assertFalse(row["cut"])
            self.assertEqual([p["id"] for p in row["players"]], list(range(1, 7)))
            self.assertEqual([p["x"] for p in row["players"]], [b[0] for b in boxes])

    def test_recover_only_unique_measured_boxes_between_matching_anchors(self):
        from api.vision_worker import recover

        def frame(ms, *players):
            return dict(ms=ms, players=list(players), cut=False, gap=False)

        left = dict(id=1, x=20, y=10, w=14, h=40, team="A")
        right = dict(left, x=32)
        weak = dict(x=25, y=11, w=13, h=39, team=None, score=0.16, pitch=None, shirt=None)
        other = dict(left, id=2, x=100)

        def attempt(candidates, *, middle=other, end=right, **patch):
            frames = [frame(0, left), frame(30, middle), frame(90, end)]
            frames[1].update(patch)
            recover(frames, [[], candidates, []])
            return frames[1]["players"]

        self.assertEqual(attempt([weak]), [other, dict(weak, id=1, recovered=True)])
        self.assertNotIn("id", weak)
        self.assertEqual(attempt([dict(weak, x=34)], end=dict(right, x=62)), [other])
        unknown = [frame(0, dict(left, team=None)), frame(30, other),
                   frame(90, dict(right, team=None))]
        recover(unknown, [[], [dict(weak, team="A")], []])
        self.assertIsNone(unknown[1]["players"][1]["team"])
        for candidates in ([], [weak, dict(weak, x=26)], [dict(weak, x=42)],
                           [dict(weak, team="B")], [dict(weak, h=70)]):
            self.assertEqual(attempt(candidates), [other])
        for override in (dict(cut=True), dict(gap=True), dict(end=dict(right, team="B"))):
            self.assertEqual(attempt([weak], **override), [other])
        self.assertEqual(attempt([weak], players=[]), [])
        self.assertEqual(len(attempt([weak], middle=dict(other, x=28))), 1)
        frames = [frame(0, left), frame(30, other), frame(60, other), frame(90, right)]
        recover(frames, [[], [weak], [], []])
        self.assertEqual(frames[1]["players"], [other])

    def test_tall_unclassified_merge_cannot_take_a_known_shirt(self):
        tracks = Tracks()
        blue = dict(x=30, y=20, h=40, w=14, team="A")
        merged = dict(blue, team=None, h=62)
        tracks.update([blue], 0)
        tracks.update([merged], 40)
        self.assertNotEqual(merged["id"], blue["id"])
        separated = [dict(x=32, y=20, h=41, w=14, team="A"),
                     dict(x=29, y=38, h=48, w=15, team=None)]
        tracks.update(separated, 80)
        self.assertEqual(separated[0]["id"], blue["id"])

    def test_weak_box_contested_by_two_tracks_stays_unassigned(self):
        from api.vision_worker import recover

        pair = [dict(id=i, x=x, y=20, w=14, h=40, team="A")
                for i, x in enumerate((30, 42), 1)]
        other = dict(pair[0], id=3, x=200)
        frames = [dict(ms=i * 30, players=ps, cut=False, gap=False)
                  for i, ps in enumerate([pair, [other], pair[::-1]])]
        recover(frames, [[], [dict(x=36, y=20, w=14, h=40, team="A")], []])
        self.assertEqual(frames[1]["players"], [other])

    def test_pan_with_new_entrants_and_one_distant_player(self):
        tracks = Tracks()
        anchors = [dict(x=i * 80, y=30, w=12, h=40 if i else 18, team="A")
                   for i in range(8)]
        tracks.update(anchors, 0)
        current = [dict(x=i * 80 + 25, y=30, w=12, h=40 if i else 18, team="A")
                   for i in range(11)]
        self.assertTrue(tracks.consistent_pan(current, 50))
        tracks.update(current, 50)
        self.assertEqual([p["id"] for p in current[1:8]], list(range(2, 9)))

    def test_reserve_needs_grass_beside_feet_not_just_inside_field_hull(self):
        field = np.full((180, 400, 3), [30, 120, 40], np.uint8)
        detector = Mock()

        def detect(image, *, reserve):
            reserve.extend([(30, 30, 14, 40, 0.17), (180, 30, 14, 40, 0.16)])
            return [], []

        detector.detect.side_effect = detect
        scene = Scene(detector)
        scene.kits.centres = np.array([[30., 20., 150.], [200., 120., 20.]])
        field[20:70, 5:90] = [200, 200, 200]
        field[30:70, 180:194] = [30, 20, 150]
        reserve = []
        scene.frame(field, 0, 0, False, reserve)
        self.assertEqual([p["x"] for p in reserve], [180])

    def test_shared_pan_recovers_player_without_inventing_a_missing_box(self):
        tracks = Tracks()

        def frame(ms, shift, count):
            people = [dict(x=40 + i * 76 + shift, y=23 + i * 5, w=16, h=40,
                           team="A" if i % 2 else "B") for i in range(count)]
            original = [dict(p) for p in people]
            tracks.update(people, ms)
            ids = [p.pop("id") for p in people]
            self.assertEqual(people, original)
            return ids

        ids = frame(0, 0, 6)
        self.assertEqual(frame(33, 22, 5), ids[:5])
        self.assertEqual(frame(66, 44, 6), ids)
        tracks.last.clear()
        self.assertTrue(set(frame(99, 66, 6)).isdisjoint(ids))

    def test_fresh_box_takes_precedence_over_stale_neighbour_and_respects_team(self):
        tracks = Tracks()

        def frame(ms, *rows):
            people = [dict(x=x, y=20, w=16, h=40, team=side) for x, side in rows]
            tracks.update(people, ms)
            return [p["id"] for p in people]

        self.assertEqual(frame(0, (20, "A"), (36, "A")), [1, 2])
        self.assertEqual(frame(40, (26, "A")), [1])
        self.assertEqual(frame(80, (32, "A")), [1])
        self.assertEqual(frame(120, (36, "A")), [1])
        self.assertEqual(frame(160, (38, "B")), [3])

    def test_width_change_keeps_shirt_centred(self):
        tracks = Tracks()
        for ms, x, w in [(0, 80, 10), (33, 62, 46), (66, 80, 10)]:
            people = [dict(x=x, y=23, w=w, h=36, team="A")]
            tracks.update(people, ms)
            self.assertEqual(people[0]["id"], 1)

    @unittest.skipUnless(find_spec("av"), "gap flags come from the video worker")
    def test_identity_survives_timing_jitter_but_not_missing_footage(self):
        from fractions import Fraction

        from api.video_worker import gap_indices

        field = np.full((180, 400, 3), [30, 120, 40], np.uint8)
        detector = Mock()
        detector.detect.return_value = [(28, 31, 12, 30, 0.9)], []
        steps = [4, 4, 4, 2, 3, 1, 2, 3, 4, 1, 2, 3] * 3 + [5]
        steps += steps[:12] + [30] + steps[:12]
        pts = [0]
        for step in steps:
            pts.append(pts[-1] + step)
        flags = set(gap_indices(pts, Fraction(1, 120)))
        scene = Scene(detector)
        ids = [
            p["id"]
            for i, at in enumerate(pts)
            for p in scene.frame(field, round(at * 1000 / 120), at, i in flags)["players"]
        ]
        drop = len(steps) - 12
        self.assertEqual(ids, [1] * drop + [2] * (len(pts) - drop))

    def test_scene_resets_and_missing_ball(self):
        field = np.full((180, 400, 3), [30, 120, 40], np.uint8)
        detector = Mock()
        boxes = [(28, 31, 12, 30, 0.9)]
        detector.detect.return_value = boxes, [(42, 60, 6, 6, 0.83)]
        scene = Scene(detector)
        first = scene.frame(field, 0, 13, False)
        assert first["ball"] is not None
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
        ball = ball_observation(boxes, mask, (0, 45, 60), 50)
        assert ball is not None
        self.assertEqual(ball["x"], 48)
        self.assertEqual(ball["radius"], 3)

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
            detector = YoloX()
            image = np.zeros((540, 960, 3), np.uint8)
            raw[0, 1620, 4:6] = [0.5, 0.4]
            people, balls = detector.detect(image)
            reserve = []
            self.assertEqual(detector.detect(image, reserve=reserve), [people, balls])
            self.assertEqual(reserve, [(234, 234, 12, 12, 0.2)])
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
        self.assertEqual(result.get("palette"), {})
        self.assertIsNone(result["scoreboard"])
        self.assertEqual(result["frames"][0]["ms"], 0)
        self.assertEqual(result["frames"][-1]["ms"], 501)
        self.assertEqual(result["frames"][-1]["pts"], pts[-1])
