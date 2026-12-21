import unittest

from tracking.coordinates import normalized_to_metres
from tracking.models import PitchDimensions, TrackingError


class CoordinateTests(unittest.TestCase):
    def test_landmarks_and_out_of_play(self):
        pitch = PitchDimensions(105, 68)
        for source, target in [((0, 0), (0, 0)), ((1, 1), (105, 68)),
                               ((1, 0), (105, 0)), ((0, 1), (0, 68)),
                               ((.5, .5), (52.5, 34)), ((-.1, 1.5), (-10.5, 102))]:
            self.assertEqual(normalized_to_metres(*source, pitch), target)
        self.assertEqual(normalized_to_metres(.5, .5, PitchDimensions(100, 70)), (50, 35))

    def test_invalid_dimensions_and_coordinates(self):
        for bad in [True, None, float("inf"), float("nan"), "0"]:
            with self.assertRaises(TrackingError):
                normalized_to_metres(bad, 0, PitchDimensions(105, 68))
        for bad in [0, -1, False, float("nan")]:
            with self.assertRaises(TrackingError):
                normalized_to_metres(1, 1, PitchDimensions(105, bad))
