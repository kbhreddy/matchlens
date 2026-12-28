"""Local colour tiles on fictional broadcasts."""

import unittest
from importlib.util import find_spec

if not find_spec("PIL") or not find_spec("cv2") or not find_spec("numpy"):
    raise unittest.SkipTest("Optional video dependencies missing")

import cv2 as cv  # noqa: E402
import numpy as np  # noqa: E402

from api.scoreboard import tiles  # noqa: E402


class Scoreboard(unittest.TestCase):
    def test_kit_tiles_require_two_matching_baselines(self):
        image = np.zeros((145, 920, 3), np.uint8)
        self.assertIsNone(tiles(image))
        for x, name, colour in [(508, "ABC", (177, 80, 32)), (680, "DEF", (37, 38, 190))]:
            cv.rectangle(image, (x, 18), (x + 80, 55), colour, -1)
            for i, char in enumerate(name):
                cv.putText(
                    image,
                    char,
                    (x + 7 + i * 23, 46),
                    cv.FONT_HERSHEY_SIMPLEX,
                    0.9,
                    (255, 255, 255),
                    3,
                )
        self.assertEqual(tiles(image), {"ABC": "#2050b1", "DEF": "#be2625"})
        cv.putText(image, "K", (584, 46), cv.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 3)
        self.assertIsNone(tiles(image))
        image[:, :650] = 0
        self.assertIsNone(tiles(image))
