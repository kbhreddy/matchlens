"""CIELAB distances use the standard L* range and a common ambiguity margin."""

import unittest
from importlib.util import find_spec
from typing import TYPE_CHECKING

VIDEO = all(find_spec(name) for name in ("cv2", "numpy", "scipy"))
if TYPE_CHECKING or VIDEO:
    import numpy as np

    from api.detection import LabKits, distinct_kits, lab, nearest_kit


@unittest.skipUnless(VIDEO, "Video dependencies missing")
class LabKitTests(unittest.TestCase):
    def test_cie76_units_and_ambiguity_boundary(self):
        black, white = lab([[0, 0, 0], [255, 255, 255]])
        self.assertAlmostEqual(float(np.linalg.norm(white - black)), 100, places=1)
        self.assertEqual(nearest_kit([1.0, 11.0]), "A")
        self.assertIsNone(nearest_kit([1.0, 10.999]))
        self.assertEqual(nearest_kit([15.0, 4.0]), "B")
        self.assertIsNone(nearest_kit([70.0, 90.0]))

    def test_centre_separation_and_missing_shirts(self):
        grey = np.array([50.0, 0, 0])
        self.assertTrue(distinct_kits(grey, grey + [10.0, 0, 0]))
        self.assertFalse(distinct_kits(grey, grey + [9.999, 0, 0]))
        self.assertEqual(LabKits().classify([None] * 8), [None] * 8)

    def test_near_identical_greys_cannot_seed_two_teams(self):
        kits = LabKits()
        self.assertEqual(kits.classify([[100] * 3, [110] * 3] * 4), [None] * 8)
        self.assertIsNone(kits.centres)
        self.assertEqual(set(kits.classify([[40] * 3, [205] * 3] * 4)), {"A", "B"})
        self.assertIsNone(kits.classify([[125] * 3])[0])

    def test_close_distinct_shirt_shades_share_a_canonical_swatch(self):
        from api.detection import Kits

        kits = Kits()
        kits.centres = np.array([[40] * 3, [200] * 3])
        shirts = [np.array([15, 220, 210]), np.array([16, 221, 209])]
        players = [dict(id=i, team=None) for i in range(2)]
        for _ in range(3):
            kits.confirm_colours(players, shirts)
        self.assertEqual(players[0]["color"], players[1]["color"])
