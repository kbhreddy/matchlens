"""The player and ball detectors are separate. No CV packages are needed here."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
