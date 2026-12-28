"""Frame-to-frame motion must come from distributed background evidence."""

import unittest
from importlib.util import find_spec
from typing import TYPE_CHECKING

VISION = find_spec("cv2") and find_spec("numpy")
if TYPE_CHECKING or VISION:
    import cv2 as cv
    import numpy as np

    from api.camera_motion import CameraMotion


@unittest.skipUnless(VISION, "optional video dependencies")
class CameraMotionTests(unittest.TestCase):
    def field(self, seed):
        image = np.full((360, 640, 3), (48, 143, 49), np.uint8)
        rng = np.random.default_rng(seed)
        for point in rng.integers([20, 25], [620, 335], (130, 2)):
            tone = int(rng.integers(80, 232))
            cv.circle(image, tuple(point), int(rng.integers(2, 7)), (tone, tone, tone), -1)
        return image

    def test_pan_zoom_and_rotation_return_original_image_coordinates(self):
        image = self.field(1)
        affine = cv.getRotationMatrix2D((320, 180), 1.5, 1.05)
        affine[:, 2] += (31, -7)
        next_image = cv.warpAffine(image, affine, (640, 360))
        for scale in (1, 2, 3):
            with self.subTest(scale=scale):
                camera = CameraMotion()
                for frame in (image, next_image):
                    view = cv.resize(frame, (640 * scale, 360 * scale))
                    # A sharp static graphic cannot provide the camera transform.
                    view[: 50 * scale, : 180 * scale] = 0
                    cv.putText(
                        view,
                        "REPLAY",
                        (8 * scale, 32 * scale),
                        cv.FONT_HERSHEY_SIMPLEX,
                        scale,
                        (255, 255, 255),
                        scale,
                    )
                    result = camera.update(view, [])
                assert result is not None
                points = np.array([[80, 100], [480, 280], [500, 90]], np.float32)
                observed = cv.transform(points[None] * scale, result)
                expected = cv.transform(points[None], affine) * scale
                np.testing.assert_allclose(observed, expected, atol=scale * 1.5)

    def test_player_only_motion_is_not_camera_motion(self):
        camera = CameraMotion()
        unmasked = CameraMotion()
        texture = self.field(2)
        for dx in (0, 16):
            image = np.full_like(texture, (48, 143, 49))
            players = []
            for x, y in [(90, 70), (315, 20), (460, 180), (120, 230), (520, 70)]:
                image[y : y + 80, x + dx : x + dx + 40] = texture[y : y + 80, x : x + 40]
                cv.rectangle(image, (x + dx, y), (x + dx + 39, y + 79), (200, 200, 200), 2)
                players.append(dict(x=x + dx, y=y, w=40, h=80))
            control = unmasked.update(image, [])
            self.assertIsNone(camera.update(image, players))
        self.assertIsNotNone(control)

    def test_reset_unrelated_view_and_resolution_change_do_not_link_shots(self):
        camera = CameraMotion()
        a, b = self.field(3), self.field(4)
        self.assertIsNone(camera.update(a, []))
        self.assertIsNone(camera.update(b, []))
        self.assertIsNotNone(camera.update(b, []))
        camera.reset()
        self.assertIsNone(camera.update(b, []))
        self.assertIsNone(camera.update(cv.resize(b, (1280, 720)), []))

    def test_one_local_patch_is_insufficient(self):
        image = np.full((360, 640, 3), (48, 143, 49), np.uint8)
        for x in range(100, 185, 16):
            for y in range(125, 175, 16):
                cv.circle(image, (x, y), 3, (230, 230, 230), -1)
        camera = CameraMotion()
        camera.update(image, [])
        self.assertIsNone(camera.update(image, []))

    @unittest.skipUnless(find_spec("scipy"), "optional video dependencies")
    def test_source_gap_resets_textured_view_before_flow(self):
        from unittest.mock import patch

        from api.vision_worker import Scene

        scene = Scene(None)
        image = self.field(7)
        scene.frame(image, 0, 0, False)
        with patch("api.camera_motion.cv.calcOpticalFlowPyrLK") as flow:
            scene.frame(image, 50, 1, True)
            flow.assert_not_called()
