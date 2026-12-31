"""Decode synthetic movies with the same isolated CLI used by the local API."""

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


def _screen_rows(stride, height, top, bottom, time_ms):
    """Synthetic picture with player controls fading away after two seconds."""
    dark = bytes([18]) * stride
    picture = bytes([170]) * stride
    rows = [dark] * top + [picture] * (height - top - bottom) + [dark] * bottom
    if time_ms < 2000 and bottom >= 100:
        # Shade both the margin and the first picture rows, then draw a thin seek bar.
        for y in range(bottom):
            rows[-1 - y] = bytes([37 + 8 * y // bottom]) * stride
        shade = bytes([74]) * (stride // 4) + bytes([36]) * (stride - stride // 4)
        rows[top : top + 8] = [shade] * 8
        rows[-24:-21] = [picture] * 3
    if time_ms < 2000 and bottom >= 16:
        button = bytes([220]) * (stride // 12)
        for y in range(-12, -4):
            x = stride // 2
            rows[y] = rows[y][:x] + button + rows[y][x + len(button) :]
    return b"".join(rows)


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
        bars=None,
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
                luma = frame.planes[0]
                if bars is None:
                    # The left half is white. A clockwise rotation puts white on top.
                    row = bytes([235]) * (width // 2) + bytes([16]) * (luma.line_size - width // 2)
                    luma.update(row * luma.height)
                else:
                    top, bottom = bars(time_ms)
                    luma.update(_screen_rows(luma.line_size, height, top, bottom, time_ms))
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

    def test_recurring_fast_and_slow_cadence_preserves_pts_and_isolated_gap(self):
        points = [0]
        for delta in ([20]*8+[40])*12+[100,20,20]:
            points.append(points[-1]+delta)
        self.movie(points, rate=50)
        report = self.worker()
        ledger = json.loads((self.job / "frames.json").read_text())
        self.assertEqual(ledger["gap_indices"], [109])
        self.assertEqual(report["gaps"], 1)
        self.assertEqual([v*Fraction(ledger["time_base"])*1000 for v in ledger["pts"]], points)

    def test_long_side_of_a_mixed_cadence_is_not_missing_footage(self):
        from api.video_worker import gap_indices

        def gaps(steps):
            points = [0]
            for step in steps:
                points.append(points[-1] + step)
            return gap_indices(points, Fraction(1, 120))

        # A screen recording: steps jitter in 1/120 s. The median is 25 ms but
        # well over a quarter of the steps are 33 ms, so 42 ms is ordinary.
        mixed = [4, 4, 4, 2, 3, 1, 2, 3, 4, 1, 2, 3] * 10
        self.assertEqual(gaps([*mixed, 5, *mixed]), [])
        self.assertEqual(gaps([*mixed, 6, *mixed]), [])
        # Longer than one and a half of the common long step is still a drop.
        for drop in (7, 12, 40):
            self.assertEqual(gaps([*mixed, drop, *mixed]), [len(mixed) + 1])

    def test_frequent_loss_never_becomes_the_cadence(self):
        from api.video_worker import gap_indices

        def gaps(steps):
            points = [0]
            for step in steps:
                points.append(points[-1] + step)
            return len(gap_indices(points, Fraction(1, 1000)))

        # More than a quarter of the steps are losses. None of them is a cadence.
        self.assertEqual(gaps([40, 40, 80] * 40), 40)
        self.assertEqual(gaps([40] * 70 + [120] * 30), 30)
        self.assertEqual(gaps([40, 40, 40, 100, 100]), 2)
        self.assertEqual(gaps([40, 40, 40, 80] * 40 + [80]), 41)

    def test_a_cadence_change_elsewhere_never_hides_a_drop(self):
        from api.video_worker import gap_indices

        def gaps(steps):
            points = [0]
            for step in steps:
                points.append(points[-1] + step)
            return gap_indices(points, Fraction(1, 1000))

        steady, slower = [20] * 100, [40] * 100
        drop = [*steady, 60, *steady]
        self.assertEqual(gaps(drop), [101])
        self.assertEqual(gaps([*drop, *slower]), [101])
        self.assertEqual(gaps([*slower, *drop, *steady]), [201])
        self.assertEqual(gaps([*slower, *steady, *steady, 60]), [301])
        self.assertEqual(gaps([60, *steady, *steady, *slower]), [1])
        self.assertEqual(gaps([*drop, 60, *steady, *slower]), [101, 202])

    def test_drops_in_a_short_burst_cannot_vouch_for_each_other(self):
        from api.video_worker import gap_indices

        def gaps(steps):
            points = [0]
            for step in steps:
                points.append(points[-1] + step)
            return [points[i] - points[i - 1]
                    for i in gap_indices(points, Fraction(1, 1000))]

        steady, lossy = [25] * 300, [25, 25, 50]
        self.assertEqual(gaps([*steady, *lossy * 20, *steady]), [50] * 20)
        self.assertEqual(
            gaps([*steady, *lossy * 10, 74, *lossy * 10, *steady]),
            [50] * 10 + [74] + [50] * 10,
        )

    def test_cadence_rule_never_hides_rare_long_or_wide_drops(self):
        from api.video_worker import gap_indices

        def gaps(steps):
            points = [0]
            for step in steps:
                points.append(points[-1] + step)
            return gap_indices(points, Fraction(1, 1000))

        cadence = ([17] * 8 + [33]) * 12
        self.assertEqual(gaps(cadence), [])
        # One lost frame, or a few in a long clip, are drops and not a cadence.
        self.assertEqual(gaps([17] * 50 + [33] + [17] * 50), [51])
        self.assertEqual(len(gaps(([17] * 60 + [33]) * 4)), 4)
        # A short burst in a one-second clip is not a cadence either.
        burst = [17] * 20 + [33, 17, 17, 33, 17, 17, 33] + [17] * 20
        self.assertEqual(gaps(burst), [21, 24, 27])
        # However often they recur, steps over 50 ms or twice the usual one stay gaps.
        self.assertEqual(len(gaps(([33] * 4 + [66]) * 12)), 12)
        self.assertEqual(len(gaps(([10] * 6 + [30]) * 12)), 12)
        # Forgiving the cadence does not forgive a real drop beside it.
        self.assertEqual(gaps([*cadence, 50, *cadence]), [len(cadence) + 1])
        self.assertEqual(gaps([]), [])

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

    def test_preview_index_precedes_media_so_browsers_need_one_pass(self):
        self.movie(range(0, 240, 40))
        self.worker()
        data = (self.job / "preview.mp4").read_bytes()
        atoms, offset = [], 0
        while offset < len(data):
            atoms.append(data[offset + 4:offset + 8])
            offset += int.from_bytes(data[offset:offset + 4])
        self.assertLess(atoms.index(b"moov"), atoms.index(b"mdat"))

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
            output.truncate(1024**3 + 1)
        self.worker(error={"limit"})

    @unittest.skipUnless(find_spec("numpy"), "optional automatic crop requires NumPy")
    def test_large_screen_recording_crops_both_bars_without_changing_timing(self):
        self.movie(
            [0, 500, 1000, 2000, 2500], width=4096, height=2648, rate=2, bars=lambda _: (210, 134)
        )
        # Sparse padding exercises the inclusive upload bound without writing a GiB.
        with self.source.open("ab") as output:
            output.write((1024**3 - output.tell()).to_bytes(4, "big") + b"free")
            output.truncate(1024**3)
        report = self.worker()
        self.assertEqual((report["source_width"], report["source_height"]), (4096, 2648))
        self.assertEqual(report["crop"], dict(top=210, bottom=134, left=0, right=0))
        self.assertEqual((report["width"], report["height"]), (1280, 720))
        ledger = json.loads((self.job / "frames.json").read_text())
        self.assertEqual(ledger["gap_indices"], [3])
        with av.open(self.job / "preview.mp4") as preview:
            frames = list(preview.decode(video=0))
            self.assertEqual(
                [f.pts * f.time_base for f in frames if f.pts is not None], [0, 0.5, 1, 2, 2.5]
            )
            for frame in frames:
                luma = frame.planes[0]
                for y in (4, frame.height - 1):
                    self.assertGreater(bytes(luma)[y * luma.line_size], 120)

    @unittest.skipUnless(find_spec("numpy"), "optional automatic crop requires NumPy")
    def test_crop_uses_selected_window_before_sar_and_rotation(self):
        self.movie(
            range(0, 3000, 250),
            width=480,
            height=420,
            rate=4,
            sar=Fraction(4, 3),
            rotation=-90,
            bars=lambda ms: (30, 30) if ms >= 1000 else (0, 0),
        )
        report = self.worker(1)
        self.assertEqual(report["crop"], dict(top=30, bottom=30, left=0, right=0))
        self.assertEqual((report["width"], report["height"], report["frames"]), (360, 640, 8))

    def test_uncertain_or_changing_borders_keep_the_whole_picture(self):
        for times, bars in (
            ([0, 40], lambda _: (40, 30)),
            (range(0, 400, 40), lambda _: (70, 0)),
            (range(0, 400, 40), lambda _: (10, 10)),
            (range(0, 400, 40), lambda ms: (40, 30) if ms < 320 else (0, 0)),
            (range(0, 400, 40), lambda ms: (40, 30) if ms == 0 else (30, 40)),
        ):
            with self.subTest(times=times, bars=bars):
                self.movie(times, width=640, height=430, bars=bars)
                report = self.worker()
                self.assertEqual(report["crop"], dict(top=0, bottom=0, left=0, right=0))
                self.assertEqual((report["width"], report["height"]), (640, 430))
                self.assertEqual(report["frames"], len(times))

    def test_source_dimensions_have_independent_side_and_area_bounds(self):
        from api.video_worker import Rejected, _check_size

        for width, height in ((4096, 3072), (3072, 4096)):
            _check_size(width, height)
        for width, height in ((4098, 720), (720, 4098), (4096, 3074)):
            with self.assertRaises(Rejected):
                _check_size(width, height)

    @unittest.skipUnless(sys.platform in ("darwin", "linux"), "requires resource limits")
    def test_worker_file_limit_stays_at_128_mib(self):
        script = (
            "import resource; from api.video_worker import _limit_process; "
            "_limit_process(); print(resource.getrlimit(resource.RLIMIT_FSIZE)[0])"
        )
        limit = subprocess.check_output([sys.executable, "-c", script])
        self.assertEqual(int(limit), 128 * 1024**2)

    @unittest.skipUnless(find_spec("numpy"), "optional automatic crop requires NumPy")
    def test_border_change_retry_never_rewinds_progress(self):
        from unittest.mock import patch

        from api.video_worker import _run

        self.movie(range(0, 8000, 500), width=640, height=430, rate=2,
                   bars=lambda ms: (40, 30) if ms < 7000 else (0, 0))
        write = Path.write_text
        progress = []

        def capture(path, value, *args, **kwargs):
            if path.name == "progress.txt":
                progress.append(int(value))
            return write(path, value, *args, **kwargs)

        with patch.object(Path, "write_text", capture):
            _run(self.job, "0")
        self.assertEqual(progress, sorted(progress))
        self.assertEqual(progress[-1], 100)
