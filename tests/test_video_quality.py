"""Exercise the preview encoder on portable, lossless synthetic footage."""

import tempfile
import unittest
from fractions import Fraction
from importlib.util import find_spec
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

if TYPE_CHECKING or (find_spec("av") and find_spec("numpy")):
    import av
    import numpy as np

    from api.video_worker import Rejected, _run


def _luma(frame):
    plane = frame.planes[0]
    return np.frombuffer(plane, np.uint8).reshape(frame.height, -1)[:, : frame.width]


def _movie(job: Path, *, noise=False):
    rng = np.random.default_rng(4)
    width, height = (640, 360) if noise else (320, 180)
    grass = rng.integers(88, 112, (height, width), dtype=np.uint8)
    with av.open(job / "source.mp4", "w") as output:
        stream = output.add_stream("libx264", rate=30, options={"crf": "0", "preset": "ultrafast"})
        stream.cctx.width, stream.cctx.height = width, height
        for i in range(120 if noise else 45):
            frame = av.VideoFrame.solid(width, height)
            pixels = _luma(frame)
            if noise:
                pixels[:] = rng.integers(16, 235, pixels.shape, dtype=np.uint8)
            else:
                # Pan across fine grass texture, a narrow pitch line and a moving shirt.
                pixels[:] = np.roll(grass, i * 2, axis=1)
                pixels[:, 80 + i * 2 : 82 + i * 2] = 220
                pixels[70:110, 120 + i : 136 + i] = 40
                pixels[80:84, 120 + i : 136 + i] = 160
            frame.pts, frame.time_base = i, Fraction(1, 30)
            output.mux(stream.encode(frame))
        output.mux(stream.encode())


@unittest.skipUnless(find_spec("av") and find_spec("numpy"), "requires PyAV and NumPy")
class PreviewQualityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.job = Path(folder.name)

    def test_moving_detail_survives_at_source_times(self):
        _movie(self.job)
        _run(self.job, "0")
        errors = []
        with (
            av.open(self.job / "source.mp4") as source,
            av.open(self.job / "preview.mp4") as preview,
        ):
            for a, b in zip(source.decode(video=0), preview.decode(video=0), strict=True):
                assert a.pts is not None and b.pts is not None
                self.assertEqual(a.pts * a.time_base, b.pts * b.time_base)
                errors.append(np.mean((_luma(a).astype(np.float32) - _luma(b)) ** 2))
        self.assertEqual(len(errors), 45)
        # Below two luma levels RMS across the sequence, including moving edges.
        self.assertLess(float(np.mean(errors)), 4)

    def test_unpredictable_detail_is_rate_limited(self):
        _movie(self.job, noise=True)
        _run(self.job, "0")
        # A 4 s sequence plus one second of buffer at 15 Mb/s, with mux overhead.
        self.assertLess((self.job / "preview.mp4").stat().st_size, 15_000_000 * 5 / 8 + 16_384)

    def test_post_encode_size_limit_also_applies_without_os_limits(self):
        _movie(self.job)
        with (
            patch("api.video_worker.MAX_PREVIEW_BYTES", 100),
            self.assertRaisesRegex(Rejected, "limit"),
        ):
            _run(self.job, "0")
        self.assertFalse((self.job / "report.json").exists())
