"""The player and ball detectors are separate. No CV packages are needed here."""

import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

from api import player_detector
from api.player_detector import SplitDetector, distinct, local_defaults, people_boxes, selected

BALL = (50, 50, 8, 8, 0.9)


class Fake:
    def __init__(self, people=(), weak=(), balls=()):
        self.people, self.weak, self.balls = list(people), list(weak), list(balls)
        self.asked = []

    def detect(self, image, *, reserve=None):
        self.asked.append(reserve is not None)
        if reserve is not None:
            reserve.extend(self.weak)
        return [list(self.people), list(self.balls)]


class DistinctTests(unittest.TestCase):
    def test_keeps_the_higher_score_of_a_duplicate_at_any_scale(self):
        for k in (1, 7):
            a = (10 * k, 10 * k, 20 * k, 50 * k, 0.5)
            b = (11 * k, 10 * k, 20 * k, 50 * k, 0.9)
            self.assertEqual(distinct([a, b]), [b])

    def test_keeps_people_who_merely_overlap(self):
        # IoU 0.6, as with two players in contact.
        a, b = (0, 0, 40, 100, 0.9), (10, 0, 40, 100, 0.8)
        self.assertEqual(distinct([a, b]), [a, b])

    def test_a_weak_copy_of_a_strong_box_is_not_a_second_person(self):
        strong = (0, 0, 40, 100, 0.9)
        other = (200, 0, 40, 100, 0.2)
        self.assertEqual(distinct([(1, 0, 40, 100, 0.2), other], [strong]), [other])


class BodyCropTests(unittest.TestCase):
    def setUp(self):
        self.full = dict(x=100, y=20, w=40, h=100, team="A", score=0.4)
        self.crop = dict(x=102, y=45, w=36, h=75, team="A", score=0.5)
        self.previous = [dict(self.crop, x=98)]

    def test_keeps_full_measurement_and_aligned_samples_despite_higher_crop_score(self):
        other = dict(self.full, x=250, team="B")
        players = [other, self.crop, self.full]
        result = player_detector.without_body_crops(
            players, ["B", "A", "A"], [1, 2, 3], self.previous
        )
        self.assertEqual(result, ([other, self.full], ["B", "A"], [1, 3]))
        self.assertEqual(len(players), 3)

    def test_tolerates_rounding_at_the_feet_at_different_scales(self):
        for scale in (1, 3):
            for dy in (-2, 2):
                full, crop = [
                    dict(p, **{key: scale * p[key] for key in ("x", "y", "w", "h")})
                    for p in (self.full, dict(self.crop, y=45 + dy))
                ]
                result = player_detector.without_body_crops(
                    [full, crop], ["A", "A"], [1, 2], [full]
                )
                self.assertEqual(result[0], [full])

    def test_preserves_opponents_separate_feet_and_ambiguous_history(self):
        for crop, history in (
            (dict(self.crop, team="B"), self.previous),
            (dict(self.crop, team=None), self.previous),
            (dict(self.crop, y=38), self.previous),
            (dict(self.crop, x=107), self.previous),
            (self.crop, []),
            (self.crop, [dict(self.full, x=150)]),
            (self.crop, [*self.previous, dict(self.full, x=130)]),
        ):
            players = [self.full, crop]
            result = player_detector.without_body_crops(
                players, ["A", crop["team"]], [1, 2], history
            )
            self.assertEqual(result[0], players)

    def test_a_third_player_entering_contact_blocks_suppression(self):
        players = [self.full, self.crop, dict(self.full, x=130, team="B")]
        result = player_detector.without_body_crops(
            players, ["A", "A", "B"], [1, 2, 3], self.previous
        )
        self.assertEqual(result[0], players)


class SplitBodyTests(unittest.TestCase):
    """One body returned as two part boxes, with no full box in the current frame."""

    def setUp(self):
        def box(x, y, w, h, team="A"):
            return dict(x=x, y=y, w=w, h=h, team=team, score=0.5)

        self.box = box
        self.full = box(123, 413, 25, 77)
        self.top = box(122, 413, 21, 43)
        self.legs = box(123, 432, 24, 57)

    def kept(self, players, previous):
        return player_detector.without_body_crops(
            players, list(range(len(players))), list(range(len(players))), previous
        )

    def test_keeps_the_measured_feet_fragment_in_any_order_and_scale(self):
        for scale in (1, 3):
            full, top, legs = [
                dict(p, **{k: scale * p[k] for k in ("x", "y", "w", "h")})
                for p in (self.full, self.top, self.legs)
            ]
            self.assertEqual(self.kept([top, legs], [full]), ([legs], [1], [1]))
            self.assertEqual(self.kept([legs, top], [full]), ([legs], [0], [0]))

    def test_keeps_two_players_without_single_body_evidence(self):
        far = self.box(400, 100, 25, 77)
        for players, previous in (
            ([self.top, self.legs], []),
            ([self.top, self.legs], [far]),
            # Two boxes already touched this region, so two people were there.
            ([self.top, self.legs], [self.full, self.box(135, 420, 25, 70)]),
            # The pair reaches beyond the earlier head or feet.
            ([dict(self.top, y=400), self.legs], [self.full]),
            ([self.top, dict(self.legs, y=445)], [self.full]),
            # Off centre, as with a second player stepping out sideways.
            ([self.top, dict(self.legs, x=133)], [self.full]),
            ([self.top, dict(self.legs, team="B")], [self.full]),
            ([dict(self.top, team=None), dict(self.legs, team=None)], [self.full]),
            # Near full height boxes are two bodies.
            ([dict(self.top, h=70), dict(self.legs, y=420, h=69)], [self.full]),
            # Parts of one body overlap or meet.
            ([dict(self.top, h=25), dict(self.legs, y=450, h=39)], [self.full]),
        ):
            self.assertEqual(self.kept(players, previous)[0], players)

    def test_a_narrow_upper_part_may_sit_to_one_side_of_the_body(self):
        top = self.box(119, 413, 20, 43)
        self.assertEqual(self.kept([top, self.legs], [self.full])[0], [self.legs])

    def test_keeps_two_players_whose_boxes_only_touch_side_by_side(self):
        body = self.box(0, 0, 40, 100)
        players = [self.box(0, 0, 21, 60), self.box(20, 40, 20, 60)]
        self.assertEqual(self.kept(players, [body])[0], players)

    def test_a_split_that_persists_stops_being_suppressed(self):
        previous, shown = [self.full], []
        for n in range(30):
            history = []
            players = [dict(self.top), dict(self.legs)]
            result = player_detector.without_body_crops(
                players, [0, 1], [0, 1], previous, history, n * 40
            )
            shown.append(len(result[0]))
            previous = history
        # Bridged for at most 180 ms, then both measurements stay visible.
        self.assertEqual(shown, [1] * 5 + [2] * 25)

    def test_a_third_box_in_contact_blocks_suppression(self):
        players = [self.top, self.legs, self.box(140, 420, 25, 70, "B")]
        self.assertEqual(self.kept(players, [self.full])[0], players)

    @unittest.skipUnless(find_spec("cv2"), "The tracker needs OpenCV")
    def test_one_identity_through_split_partial_and_full_frames(self):
        from api.detection import Tracks

        tracks, previous, seen = Tracks(), [], []
        partial = self.box(120, 433, 26, 56)
        frames = [[self.full], [self.top, self.legs], [partial], [self.box(117, 415, 27, 75)]]
        for n, boxes in enumerate(frames):
            players = self.kept([dict(p) for p in boxes], previous)[0]
            tracks.update(players, n * 40, [None] * len(players), None)
            previous = players
            seen.append([p["id"] for p in players])
        self.assertEqual(seen, [seen[0]] * 4)

    def test_a_split_lasting_two_frames_stays_one_box(self):
        previous = [self.full]
        for dx in (0, 2):
            players = [dict(p, x=p["x"] + dx) for p in (self.top, self.legs)]
            history = []
            result = player_detector.without_body_crops(
                players, [0, 1], [0, 1], previous, history, dx * 20
            )
            self.assertEqual(result[0], players[1:])
            previous = history
        # The remembered body is evidence only. It moves with the measured feet.
        self.assertEqual((previous[0]["h"], previous[0]["y"]), (77, 412))


class SplitDetectorTests(unittest.TestCase):
    def test_people_and_balls_come_only_from_their_own_detector(self):
        players = Fake(people=[(0, 0, 40, 100, 0.9)], balls=[(1, 1, 8, 8, 0.99)])
        balls = Fake(people=[(300, 0, 40, 100, 0.9)], balls=[BALL])
        self.assertEqual(
            SplitDetector(players, balls).detect(None), [[(0, 0, 40, 100, 0.9)], [BALL]]
        )
        self.assertEqual(balls.asked, [False])

    def test_a_missed_ball_stays_missing(self):
        split = SplitDetector(Fake(balls=[BALL]), Fake())
        self.assertEqual(split.detect(None), [[], []])

    def test_weak_people_are_deduplicated_into_the_reserve(self):
        strong, spare = (0, 0, 40, 100, 0.9), (200, 0, 40, 100, 0.2)
        players = Fake(people=[strong], weak=[(0, 1, 40, 100, 0.2), spare])
        reserve = []
        SplitDetector(players, Fake(weak=[BALL])).detect(None, reserve=reserve)
        self.assertEqual(reserve, [spare])


class PeopleBoxTests(unittest.TestCase):
    def test_only_the_person_class_is_read_and_boxes_stay_inside_the_frame(self):
        rows = [
            ((-3.2, 10.4, 20.0, 60.0), "person", 0.912345),
            ((5.0, 5.0, 13.0, 13.0), "sports ball", 0.99),
            ((30.0, 10.0, 50.0, 70.0), "person", 0.123456),
            ((60.0, 10.0, 80.0, 70.0), "person", 0.05),
            ((99.8, 10.0, 130.0, 70.0), "person", 0.9),
        ]
        strong, weak = people_boxes(rows, 100, 100, weak=True)
        self.assertEqual(strong, [(0, 10, 20, 50, 0.912)])
        self.assertEqual(weak, [(30, 10, 20, 60, 0.12346)])
        self.assertEqual(people_boxes(rows, 100, 100, weak=False)[1], [])


class SelectionTests(unittest.TestCase):
    def test_yolox_is_the_default_and_typos_do_not_fall_back(self):
        self.assertEqual(selected({}), "yolox")
        self.assertEqual(selected({"MATCHLENS_PLAYER_DETECTOR": "rfdetr"}), "rfdetr")
        with self.assertRaises(ValueError):
            selected({"MATCHLENS_PLAYER_DETECTOR": "rf-detr-xl"})



class LocalDefault(unittest.TestCase):
    @mock.patch("sys.stderr")
    def test_a_private_file_picks_the_detector_only_when_it_can_work(self, _stderr):
        with tempfile.TemporaryDirectory() as folder:
            settings = Path(folder) / "detector.env"
            python = Path(folder) / "python"
            python.touch()
            weights = Path(folder) / "weights.pth"
            weights.touch()

            def load(environ, interpreter=python):
                settings.write_text(
                    "# this Mac only\nMATCHLENS_PLAYER_DETECTOR=rfdetr\n"
                    f"MATCHLENS_VISION_PYTHON={interpreter}\n"
                    f"MATCHLENS_RFDETR_WEIGHTS={weights}\nPATH=/nowhere\n"
                )
                local_defaults(settings, environ)
                return environ

            chosen = load({"PATH": "/bin"})
            self.assertEqual(chosen["MATCHLENS_PLAYER_DETECTOR"], "rfdetr")
            self.assertEqual(chosen["PATH"], "/bin")
            explicit = {"MATCHLENS_PLAYER_DETECTOR": "yolox"}
            self.assertEqual(load(explicit), {"MATCHLENS_PLAYER_DETECTOR": "yolox"})
            self.assertEqual(load({}, Path(folder) / "gone"), {})
            # A path with spaces may be quoted, with spaces around the equals sign.
            spaced = Path(folder) / "my env"
            spaced.touch()
            self.assertEqual(
                load({}, f' "{spaced}" ')["MATCHLENS_VISION_PYTHON"], str(spaced)
            )
            settings.write_text("MATCHLENS_PLAYER_DETECTOR=rfdetr\n")
            bare = {}
            local_defaults(settings, bare)
            self.assertEqual(bare, {})
            settings.write_text(
                f"MATCHLENS_PLAYER_DETECTOR=rfdetr\nMATCHLENS_VISION_PYTHON={python}\n"
            )
            with mock.patch("api.player_detector.WEIGHTS", Path(folder) / "no.pth"):
                unweighted = {}
                local_defaults(settings, unweighted)
            self.assertEqual(unweighted, {})
            missing = {}
            local_defaults(Path(folder) / "absent.env", missing)
            self.assertEqual(missing, {})

if __name__ == "__main__":
    unittest.main()
