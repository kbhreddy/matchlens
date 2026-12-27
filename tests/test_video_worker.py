"""Decode tiny synthetic movies with the same isolated CLI used by the local API."""

import json
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from importlib.util import find_spec
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING or find_spec("av"):
    import av


@unittest.skipUnless(find_spec("av"), "optional video worker requires PyAV")
class VideoWorkerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.job = Path(folder.name)
        self.source = self.job / "source.mp4"

    def movie(
        self,
        times_ms,
        *,
        rotation=0,
        rate: int | Fraction = 25,
        container="mp4",
        width=64,
        height=32,
        sar: Fraction | None = None,
        faststart=False,
        audio=False,
    ):
        options = {"movflags": "faststart"} if faststart else {}
        with av.open(self.source, "w", format=container, options=options) as output:
            output.metadata["title"] = "Private title"
            stream = output.add_stream("libx264", rate=rate)
            stream.cctx.width, stream.cctx.height = width, height
            if sar:
                stream.cctx.sample_aspect_ratio = sar
            stream.cctx.gop_size = 8
            stream.time_base = stream.cctx.time_base = Fraction(1, 1000)
            stream.set_display_rotation(rotation)
            if audio:
                track = output.add_stream("aac", rate=48000)
                silence = av.AudioFrame(format="fltp", layout="stereo", samples=1024)
                silence.sample_rate = 48000
                silence.pts = 0
                for plane in silence.planes:
                    plane.update(bytes(plane.buffer_size))
                output.mux(track.encode(silence))
                output.mux(track.encode())
            for time_ms in times_ms:
                frame = av.VideoFrame.solid(width, height)
                # The left half is white. A clockwise rotation puts white on top.
                luma = frame.planes[0]
                row = bytes([235]) * (width // 2) + bytes([16]) * (luma.line_size - width // 2)
                luma.update(row * luma.height)
                frame.pts, frame.time_base = time_ms, Fraction(1, 1000)
                output.mux(stream.encode(frame))
            output.mux(stream.encode())

    def worker(self, start: int | str = 0, error=None):
        task = subprocess.run(
            [sys.executable, "-m", "api.video_worker", str(self.job), str(start)],
            capture_output=True,
            timeout=15,
        )
        self.assertEqual((task.stdout, task.stderr), (b"", b""))
        report = self.job / "report.json"
        if error:
            self.assertNotEqual(task.returncode, 0)
            self.assertFalse(report.exists())
            self.assertFalse((self.job / "preview.mp4").exists())
            self.assertIn((self.job / "error.txt").read_text(), error)
            return {}
        self.assertEqual(task.returncode, 0)
        self.assertEqual((self.job / "progress.txt").read_text(), "100")
        return json.loads(report.read_text())

    def test_rotated_mov_preserves_nonzero_vfr_times_and_orientation(self):
        self.movie(
            [2040, 2080, 2120, 2240, 2280, 2320, 2350, 2410],
            rotation=-90,
            container="mov",
            audio=True,
        )
        with av.open(self.source) as source:
            self.assertEqual(len(source.streams.audio), 1)
            pts = [frame.pts for frame in source.decode(video=0) if frame.pts is not None]
            clock = str(source.streams.video[0].time_base)
        report = self.worker()
        ledger = json.loads((self.job / "frames.json").read_text())
        self.assertEqual((ledger["pts"], ledger["time_base"]), (pts, clock))
        self.assertEqual(ledger["gap_indices"], [3])
        self.assertEqual(
            (report["frames"], report["time_base"], report["gaps"]), (len(pts), clock, 1)
        )
        self.assertEqual((report["first_pts"], report["last_pts"]), (pts[0], pts[-1]))
        self.assertEqual((report["width"], report["height"], report["rotation"]), (32, 64, -90))
        self.assertGreaterEqual(report["processing_ms"], 0)
        self.assertIn("peak_mb", report)
        with av.open(self.job / "preview.mp4") as preview:
            self.assertNotIn("title", preview.metadata)
            self.assertEqual(len(preview.streams.audio), 0)
            self.assertEqual(preview.streams.video[0].name, "h264")
            frames = list(preview.decode(video=0))
            first = frames[0]
            self.assertEqual((first.width, first.height, first.rotation), (32, 64, 0))
            self.assertEqual(first.format.name, "yuv420p")
            self.assertGreater(bytes(first.planes[0])[0], 200)
            self.assertLess(bytes(first.planes[0])[50 * first.planes[0].line_size], 50)
            self.assertEqual(
                [frame.pts * frame.time_base for frame in frames if frame.pts is not None],
                [(time - pts[0]) * Fraction(clock) for time in pts],
            )

    def test_seek_from_first_presented_frame_and_exact_exclusive_end(self):
        self.movie(range(3000, 76000, 500), rate=2)
        report = self.worker(11)
        self.assertEqual((report["duration_ms"], report["frames"]), (60000, 120))
        self.assertEqual(report["first_pts"] * Fraction(report["time_base"]), 14)
        self.assertEqual(report["last_pts"] * Fraction(report["time_base"]), 73.5)
        with av.open(self.job / "preview.mp4") as preview:
            self.assertEqual(preview.duration, 60_000_000)
            self.assertEqual(len(list(preview.decode(video=0))), 120)

    def test_anamorphic_display_ratio_before_rotation(self):
        for rotation, expected in ((0, (1280, 720)), (-90, (720, 1280))):
            with self.subTest(rotation=rotation):
                self.movie([0, 40], width=1440, height=1080, sar=Fraction(4, 3), rotation=rotation)
                report = self.worker()
                self.assertEqual((report["width"], report["height"]), expected)
                ledger = json.loads((self.job / "frames.json").read_text())
                self.assertEqual(ledger["sample_aspect_ratio"], "4/3")
                with av.open(self.job / "preview.mp4") as preview:
                    self.assertEqual(preview.streams.video[0].sample_aspect_ratio, 1)
                    first = next(preview.decode(video=0))
                    self.assertEqual((first.width, first.height), expected)

    def test_edit_list_excludes_preroll_and_entire_leading_keyframe_groups(self):
        for first_ms in (-80, -400):
            with self.subTest(first_ms=first_ms):
                self.movie(range(first_ms, 480, 40))
                with av.open(self.source) as source:
                    pts = [f.pts for f in source.decode(video=0)]
                    self.assertGreater(source.streams.video[0].frames, len(pts))
                report = self.worker()
                self.assertEqual((report["frames"], report["duration_ms"]), (12, 480))
                ledger = json.loads((self.job / "frames.json").read_text())
                self.assertEqual(ledger["pts"], pts)

    def test_edit_list_does_not_hide_truncated_tail(self):
        self.movie(range(-400, 480, 40), faststart=True)
        with av.open(self.source) as source:
            positions = [p.pos for p in source.demux(video=0) if p.pos is not None]
        with self.source.open("r+b") as handle:
            handle.truncate(positions[-1])
        self.worker(error={"decode"})

    def test_short_clip_scales_and_keeps_last_frame_duration(self):
        self.movie(range(0, 240, 40), width=1600, rotation=180)
        report = self.worker()
        self.assertEqual((report["width"], report["height"]), (1280, 26))
        self.assertEqual((report["duration_ms"], report["frames"]), (240, 6))
        with av.open(self.job / "preview.mp4") as preview:
            self.assertEqual(preview.duration, 240000)

    def test_cut_between_samples_skips_preroll_and_clips_last_duration(self):
        self.movie(range(2000, 70000, 700), rate=Fraction(10, 7))
        report = self.worker(1)
        self.assertEqual(report["first_pts"] * Fraction(report["time_base"]), Fraction(34, 10))
        self.assertEqual(report["duration_ms"], 59600)
        with av.open(self.job / "preview.mp4") as preview:
            self.assertEqual(preview.duration, 59_600_000)

    def test_start_after_eof_and_outside_bounds(self):
        self.movie(range(0, 240, 40))
        for start in (1, -1, 601, "1.2"):
            with self.subTest(start=start):
                self.worker(start, error={"start"})

    def test_corrupt_and_non_movie_inputs_fail_privately(self):
        for payload in (b"", b"#EXTM3U\nfile:///missing\n", b"\x00\x00\x00\x18ftypisom"):
            self.source.write_bytes(payload)
            self.worker(error={"invalid"})

    def test_rejects_damaged_video_packets_even_after_seek(self):
        self.movie(range(2000, 8000, 40))
        data = bytearray(self.source.read_bytes())
        box = data.index(b"mdat") - 4
        end = box + int.from_bytes(data[box : box + 4], "big")
        data[end - 100 : end] = bytes(100)
        self.source.write_bytes(data)
        self.worker(1, error={"decode"})

    def test_rejects_nonmonotonic_sample_times(self):
        self.movie(range(0, 1200, 40))
        data = bytearray(self.source.read_bytes())
        # Increase the first sample's composition offset by several frame times.
        offset = data.index(b"ctts") + 16
        data[offset : offset + 4] = (3840).to_bytes(4, "big")
        self.source.write_bytes(data)
        self.worker(error={"decode"})

    def test_rejects_3gp_despite_shared_demuxer(self):
        self.movie(range(0, 240, 40), container="3gp")
        self.worker(error={"unsupported"})

    def test_rejects_excessive_frame_count(self):
        self.movie(range(0, 37000, 10), rate=100)
        self.worker(error={"limit"})

    def test_rejects_oversize_file_before_demux(self):
        with self.source.open("wb") as output:
            output.truncate(256 * 1024 * 1024 + 1)
        self.worker(error={"limit"})
