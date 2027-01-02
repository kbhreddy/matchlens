"""Manual-landmark calibration must refuse whatever its evidence cannot support."""

import unittest
from dataclasses import replace
from importlib.util import find_spec
from math import dist
from typing import TYPE_CHECKING

VISION = find_spec("cv2") and find_spec("numpy")
if TYPE_CHECKING or VISION:
    import cv2 as cv
    import numpy as np

    from api.manual_calibration import (
        Calibration,
        Propagator,
        Rejected,
        fit,
        landmarks,
        project_supported,
        verify,
    )

SIZE = (1280, 720)
FIT = "corner_far pa_far_front pa_near_front ga_far_gl ga_near_gl ga_near_front".split()
HELD = "pa_far_gl ga_far_front arc_far arc_near post_far post_near".split()


@unittest.skipUnless(VISION, "optional vision dependencies")
class ManualCalibrationTests(unittest.TestCase):
    def camera(self):
        """Pitch metres to pixels for a view of the right-hand penalty area."""
        pitch = np.array([[70, 0], [105, 0], [105, 60], [70, 60]], np.float32)
        image = np.array([[120, 110], [900, 90], [1220, 600], [40, 520]], np.float32)
        return cv.getPerspectiveTransform(pitch, image)

    def pixels(self, names, camera=None, noise=0.0):
        table = landmarks("right")
        camera = self.camera() if camera is None else camera
        points = cv.perspectiveTransform(np.array([[table[n] for n in names]]), camera)[0]
        rng = np.random.default_rng(7)
        return {n: tuple(p + rng.normal(0, noise, 2)) for n, p in zip(names, points, strict=True)}

    def test_held_out_landmarks_are_within_half_a_metre(self):
        calibration = fit(self.pixels(FIT, noise=1.0), "right", SIZE)
        report = verify(calibration, self.pixels(HELD), "right")
        self.assertTrue(report["trusted"])
        self.assertLess(report["max_m"], 0.5)
        self.assertGreater(len(report["error_px"]), 0)

    def test_degenerate_landmarks_are_refused(self):
        good = self.pixels(FIT)
        cases = {
            "three points": self.pixels(FIT[:3]),
            "one line": self.pixels("corner_far ga_far_gl ga_near_gl pa_far_gl".split()),
            "three of four on a line": self.pixels(
                "corner_far ga_far_gl ga_near_gl pa_far_front".split()
            ),
            "bunched": {n: (600 + i, 300 + i * i % 5) for i, n in enumerate(FIT)},
            "repeated pixel": good | {"ga_near_gl": good["ga_far_gl"]},
            "outside image": good | {"corner_far": (-40.0, 10.0)},
            "not finite": good | {"corner_far": (float("nan"), 10.0)},
            "mislabelled": good
            | {"ga_near_gl": good["ga_near_front"], "ga_near_front": good["ga_near_gl"]},
            "mirrored": {n: (SIZE[0] - x, y) for n, (x, y) in good.items()},
        }
        for name, points in cases.items():
            with self.subTest(name), self.assertRaises(Rejected):
                fit(points, "right", SIZE)

    def test_a_plausible_four_point_fit_is_not_trusted_without_independent_agreement(self):
        points = self.pixels("corner_far pa_far_front pa_near_front ga_near_gl".split())
        points["ga_near_gl"] = tuple(np.add(points["ga_near_gl"], (60, -40)))
        calibration = fit(points, "right", SIZE)
        self.assertFalse(verify(calibration, self.pixels(HELD), "right")["trusted"])
        self.assertFalse(verify(calibration, self.pixels(HELD[:2]), "right")["trusted"])

    def test_propagator_refuses_a_keyframe_that_has_not_passed_verification(self):
        wrong = self.pixels("corner_far pa_far_front pa_near_front ga_near_gl".split())
        wrong["ga_near_gl"] = tuple(np.add(wrong["ga_near_gl"], (60, -40)))
        good = fit(self.pixels(FIT), "right", SIZE)
        shifted = np.array([[1, 0, 1.0], [0, 1, 0], [0, 0, 1]]) @ good.matrix
        cases = {
            "failed check": (fit(wrong, "right", SIZE), self.pixels(HELD)),
            "two checks": (good, self.pixels(HELD[:2])),
            "matrix not from its landmarks": (replace(good, matrix=shifted), self.pixels(HELD)),
        }
        for name, (calibration, held) in cases.items():
            with self.subTest(name), self.assertRaises(Rejected):
                Propagator(calibration, held, "right")
        with self.subTest("raw"), self.assertRaises(TypeError):
            Calibration(good.matrix, good.support)  # type: ignore[call-arg]
        with self.subTest("no evidence"), self.assertRaises(TypeError):
            Propagator(good)  # type: ignore[call-arg]

    def test_verification_accepts_only_independent_well_formed_evidence(self):
        calibration = fit(self.pixels(FIT), "right", SIZE)
        held = self.pixels(HELD)
        cases = {
            "fit landmarks reused": self.pixels(FIT),
            "one fit landmark among checks": held | self.pixels(FIT[:1]),
            "fit click renamed": held | {"spot": self.pixels(FIT)["ga_far_gl"]},
            "one click, two names": held | {"spot": held["arc_far"]},
            "unknown name": held | {"nope": (600.0, 300.0)},
            "not finite": held | {"arc_far": (float("nan"), 10.0)},
            "outside image": held | {"arc_far": (-5.0, 10.0)},
            "not a pair": held | {"arc_far": (1.0, 2.0, 3.0)},
            "not numbers": held | {"arc_far": ("a", "b")},
        }
        for name, evidence in cases.items():
            with self.subTest(name), self.assertRaises(Rejected):
                verify(calibration, evidence, "right")
        with self.subTest("other end"), self.assertRaises(Rejected):
            verify(calibration, held, "left")

    def test_an_unavailable_or_invalid_mapping_is_unknown(self):
        calibration = fit(self.pixels(FIT), "right", SIZE)
        x, y = self.pixels(["spot"])["spot"]
        self.assertIsNotNone(project_supported(calibration, x, y, calibration.matrix))
        cases = {
            "unavailable": None,
            "zero": np.zeros((3, 3)),
            "not finite": np.full((3, 3), np.nan),
            "rank two": np.array([[0, 0, 90.0], [0, 0, 30.0], [0, 0, 1.0]]),
            "mirrored": np.array([[-1, 0, 188], [0, 1, 0], [0, 0, 1.0]]) @ calibration.matrix,
            "wrong shape": np.eye(2),
        }
        for name, matrix in cases.items():
            with self.subTest(name):
                self.assertIsNone(project_supported(calibration, x, y, matrix))

    def test_invalid_camera_motion_ends_the_calibration(self):
        frame = self.scene(self.camera())
        for name, affine in (
            ("singular", np.zeros((2, 3))),
            ("not finite", np.full((2, 3), np.nan)),
        ):
            with self.subTest(name):
                propagator = self.start()
                propagator.motion.update = lambda *_, a=affine: a
                self.assertIsNone(propagator.step(frame, []))
                self.assertTrue(propagator.lost)
                self.assertEqual(propagator.reason, "invalid transform")

    def test_editing_a_returned_matrix_changes_nothing_inside(self):
        frame = self.scene(self.camera())
        x, y = self.pixels(["spot"])["spot"]
        shift = np.array([[1, 0, 0.25], [0, 1, 0], [0, 0, 1.0]])
        calibration = fit(self.pixels(FIT), "right", SIZE)
        propagator = Propagator(calibration, self.pixels(HELD), "right")
        expected = project_supported(calibration, x, y, calibration.matrix)
        assert expected is not None
        for i in range(3):
            matrix = propagator.step(frame, [])
            assert matrix is not None, propagator.reason
            position = project_supported(calibration, x, y, matrix)
            assert position is not None
            self.assertLess(dist(position, expected), 0.05, f"frame {i}")
            matrix[:] = shift @ matrix
            np.testing.assert_array_equal(propagator.calibration.matrix, calibration.matrix)

    def test_malformed_camera_motion_ends_the_calibration(self):
        frame = self.scene(self.camera())
        cases = {
            "2x2": np.eye(2),
            "3x3": np.eye(3),
            "flat": np.zeros(6),
            "ragged": [[1, 0, 0], [0, 1]],
            "strings": [["1", "0", "0"], ["0", "1", "0"]],
            "objects": np.full((2, 3), None),
            "mirrored": np.array([[-1, 0, 1280], [0, 1, 0.0]]),
        }
        for name, affine in cases.items():
            with self.subTest(name):
                propagator = self.start()
                update = propagator.motion.update
                propagator.motion.update = lambda *_, a=affine: a
                self.assertIsNone(propagator.step(frame, []))
                self.assertTrue(propagator.lost)
                self.assertEqual(propagator.reason, "invalid transform")
                propagator.motion.update = update
                self.assertIsNone(propagator.step(frame, []))

    def test_malformed_held_out_evidence_is_rejected(self):
        calibration = fit(self.pixels(FIT), "right", SIZE)
        held = self.pixels(HELD)
        text = {n: (str(x), str(y)) for n, (x, y) in held.items()}
        cases = {
            "none": None,
            "list": list(held.values()),
            "numeric strings": text,
            "one numeric string": held | {"arc_far": ("600", 300)},
            "ragged": held | {"arc_far": (600, [1, 2])},
            "booleans": held | {"arc_far": (True, True)},
        }
        for name, evidence in cases.items():
            with self.subTest(name), self.assertRaises(Rejected):
                verify(calibration, evidence, "right")
            with self.subTest(name, via="propagator"), self.assertRaises(Rejected):
                Propagator(calibration, evidence, "right")
        whole = {n: (int(x), int(y)) for n, (x, y) in held.items()}
        single = {n: np.array(p, np.float32) for n, p in held.items()}
        for evidence in (whole, single):
            self.assertTrue(verify(calibration, evidence, "right")["trusted"])

    def test_booleans_mixed_into_camera_motion_end_the_calibration(self):
        frame = self.scene(self.camera())
        for flag in (True, np.True_):
            with self.subTest(type(flag)):
                propagator = self.start()
                update = propagator.motion.update
                propagator.motion.update = lambda *_, f=flag: [[f, 0.0, 0], [0, 1.0, 0]]
                self.assertIsNone(propagator.step(frame, []))
                self.assertTrue(propagator.lost)
                propagator.motion.update = update
                self.assertIsNone(propagator.step(frame, []))

    def test_booleans_mixed_into_evidence_are_rejected_even_when_they_would_pass(self):
        camera = np.array([[1, 0, 0], [0, 1, -89.0], [0, 0, 1]]) @ self.camera()
        calibration = fit(self.pixels(FIT[1:], camera), "right", SIZE)
        held = self.pixels(HELD[:2], camera)
        x = float(self.pixels(["corner_far"], camera)["corner_far"][0])
        numeric = held | {"corner_far": (x, 1.0)}
        self.assertTrue(verify(calibration, numeric, "right")["trusted"])
        for flag in (True, np.True_):
            with self.subTest(type(flag)), self.assertRaises(Rejected):
                verify(calibration, held | {"corner_far": (x, flag)}, "right")

    def test_projection_is_unknown_away_from_the_landmarks(self):
        calibration = fit(self.pixels(FIT), "right", SIZE)
        camera = self.camera()

        def pixel(x, y):
            return cv.perspectiveTransform(np.array([[(x, y)]], np.float64), camera)[0, 0]

        near = project_supported(calibration, *pixel(90, 30), calibration.matrix)
        assert near is not None
        self.assertLess(dist(near, (90, 30)), 0.1)
        for spot in ((60, 30), (104, 68.5), (106, 30)):
            self.assertIsNone(
                project_supported(calibration, *pixel(*spot), calibration.matrix), spot
            )

    def scene(self, camera):
        """Textured grass with the right-hand markings, seen by a known camera."""
        turf = np.zeros((1000, 1400, 3), np.uint8)
        rng = np.random.default_rng(3)
        turf[:] = (48, 130, 49)
        for point in rng.integers([0, 0], [1400, 1000], (2500, 2)):
            tone = int(rng.integers(-18, 18))
            cv.circle(turf, tuple(point), 4, (48 + tone, 130 + tone, 49 + tone), -1)
        # The turf lives in pitch space at 10 px per metre so that it moves with the camera.
        to_turf = np.array([[10, 0, 100], [0, 10, 100], [0, 0, 1.0]])
        frame = cv.warpPerspective(turf, camera @ np.linalg.inv(to_turf), SIZE)
        table = landmarks("right")
        lines = [
            ("corner_far", (105, 68)),
            ("corner_far", (60, 0)),
            ("pa_far_gl", "pa_far_front"),
            ("pa_far_front", "pa_near_front"),
            ("pa_near_front", (105, 54.16)),
            ("ga_far_gl", "ga_far_front"),
            ("ga_far_front", "ga_near_front"),
            ("ga_near_front", "ga_near_gl"),
        ]
        for a, b in lines:
            ends = [table[p] if isinstance(p, str) else p for p in (a, b)]
            p, q = cv.perspectiveTransform(np.array([ends], np.float64), camera)[0]
            cv.line(frame, np.rint(p).astype(int), np.rint(q).astype(int), (225, 232, 225), 3)
        return frame

    def start(self):
        calibration = fit(self.pixels(FIT), "right", SIZE)
        propagator = Propagator(calibration, self.pixels(HELD), "right")
        self.assertIsNotNone(propagator.step(self.scene(self.camera()), []))
        return propagator

    def test_a_pan_and_zoom_is_followed_within_half_a_metre(self):
        propagator = self.start()
        camera, move, matrix = self.camera(), np.eye(3), None
        for i in range(1, 31):
            move = np.array([[1 + 0.001 * i, 0, -2.0 * i], [0, 1 + 0.001 * i, 0.5 * i], [0, 0, 1]])
            matrix = propagator.step(self.scene(move @ camera), [])
        assert matrix is not None, propagator.reason
        table = landmarks("right")
        for name, pixel in self.pixels(HELD, move @ camera).items():
            mapped = cv.perspectiveTransform(np.array([[pixel]]), matrix)[0, 0]
            self.assertLess(dist(mapped, table[name]), 0.5, name)

    def test_cuts_gaps_and_lost_motion_end_the_calibration_for_good(self):
        frame = self.scene(self.camera())
        blank = np.full_like(frame, (48, 130, 49))
        for name, image, flags in (
            ("cut", frame, dict(cut=True)),
            ("gap", frame, dict(gap=True)),
            ("no camera motion", blank, {}),
        ):
            with self.subTest(name):
                propagator = self.start()
                self.assertIsNone(propagator.step(image, [], **flags))
                self.assertIsNone(propagator.step(frame, []))
                self.assertTrue(propagator.reason)

    def test_a_mapping_that_leaves_the_markings_is_unknown(self):
        """Unmodelled camera change: the image moves but the chained mapping does not."""
        propagator = self.start()
        shifted = np.array([[1, 0, 0], [0, 1, 45.0], [0, 0, 1]]) @ self.camera()
        propagator.motion.update = lambda *_: np.array([[1, 0, 0], [0, 1, 0.0]])
        self.assertIsNone(propagator.step(self.scene(shifted), []))
        self.assertEqual(propagator.reason, "markings disagree")


if __name__ == "__main__":
    unittest.main()
