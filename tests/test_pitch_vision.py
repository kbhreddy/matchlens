"""Synthetic wide views with known cameras. Landmark labels stay in tests."""

import unittest
from importlib.util import find_spec
from math import dist
from typing import TYPE_CHECKING

VISION = find_spec("cv2") and find_spec("numpy")
if TYPE_CHECKING or VISION:
    import cv2
    import numpy as np

    from api.pitch_vision import PitchMapper, project


@unittest.skipUnless(VISION, "optional vision dependencies")
class PitchVisionTests(unittest.TestCase):
    def view(self, corners, *, circle=True, size=(540, 960)):
        pitch = np.array([[0, 0], [105, 0], [105, 68], [0, 68]], np.float32)
        camera = cv2.getPerspectiveTransform(pitch, np.array(corners, np.float32))
        frame = np.full((*size, 3), (53, 126, 47), np.uint8)

        def line(points):
            pixels = cv2.perspectiveTransform(np.array([points], np.float32), camera)
            cv2.polylines(frame, [np.rint(pixels[0]).astype(np.int32)], False, (230, 235, 230), 2)

        line([*pitch, pitch[0]])
        line([(52.5, 0), (52.5, 68)])
        if circle:
            angles = np.linspace(0, 2 * np.pi, 120)
            line([(52.5 + 9.15 * np.cos(a), 34 + 9.15 * np.sin(a)) for a in angles])
        for end, front in [(0, 16.5), (105, 88.5)]:
            line([(end, 13.84), (front, 13.84), (front, 54.16), (end, 54.16)])
        return frame, camera

    def check_landmarks(self, matrix, camera):
        # Independent points unused by either the fit or the line checks.
        self.assertIsNotNone(matrix)
        landmarks = np.array(
            [[11, 34], [94, 34], [5.5, 24.84], [99.5, 43.16], [31, 12], [61, 53]], np.float32
        )
        pixels = cv2.perspectiveTransform(landmarks[None], camera)[0]
        for pixel, label in zip(pixels, landmarks, strict=True):
            result = project(matrix, *pixel)
            assert result is not None
            self.assertLess(dist(result, label), 0.5)

    def test_pan_zoom_and_perspective(self):
        mapper = PitchMapper()
        for corners in (
            [(190, 92), (755, 80), (901, 472), (42, 491)],
            [(140, 82), (730, 77), (915, 510), (-63, 515)],
            [(195, 62), (841, 95), (1065, 525), (21, 485)],
        ):
            with self.subTest(corners=corners):
                frame, camera = self.view(corners)
                self.check_landmarks(mapper.update(frame), camera)

    def test_small_occlusions_and_hd_coordinates(self):
        frame, camera = self.view(
            [(318, 136), (1551, 136), (1888, 992), (16, 992)], size=(1080, 1920)
        )
        frame[105:166, 530:694] = 40
        frame[431:486, 900:1005] = 40
        self.check_landmarks(PitchMapper().update(frame), camera)

    def test_missing_evidence_and_cuts_do_not_reuse_geometry(self):
        mapper = PitchMapper()
        corners = [(190, 92), (755, 80), (901, 472), (42, 491)]
        frame, _ = self.view(corners)
        self.assertIsNotNone(mapper.update(frame))
        no_circle, _ = self.view(corners, circle=False)
        self.assertIsNone(mapper.update(no_circle))
        self.assertIsNone(mapper.update(frame[130:, :]))
        self.assertIsNone(mapper.update(frame[:, 380:]))
        self.assertIsNone(mapper.update(np.zeros_like(frame)))
        self.assertIsNone(mapper.update(np.full_like(frame, 255)))
        self.assertIsNotNone(mapper.update(frame))

    def test_project_bounds_and_undefined_points(self):
        matrix = np.eye(3)
        self.assertEqual(project(matrix, 105, 68), [105, 68])
        self.assertEqual(project(matrix, 0, 12.3456), [0, 12.35])
        for x, y in ((-0.001, 1), (12, 68.001), (106, 34), (np.nan, 34), (22, np.inf)):
            self.assertIsNone(project(matrix, x, y))
        self.assertIsNone(project(None, 1, 1))
        self.assertIsNone(project(np.zeros((3, 3)), 1, 1))
