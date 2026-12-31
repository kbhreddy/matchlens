"""One private, bounded decode job. Run in a subprocess, never in the API process."""

import json
import struct
import sys
from collections import Counter
from collections.abc import Iterator
from contextlib import suppress
from itertools import chain, islice, pairwise
from pathlib import Path
from statistics import median
from time import monotonic

import av
from av import logging as av_logging  # pyright: ignore[reportMissingModuleSource]
from av.container import InputContainer
from av.filter import Graph

MAX_BYTES = 1024**3
MAX_PREVIEW_BYTES = 128 * 1024**2
MAX_PIXELS = 4096 * 3072
MAX_FRAMES = 3600
WINDOW = 60


class Rejected(Exception):
    """Only these short reason codes cross the worker boundary."""


class ChangedBorders(Exception):
    """Active picture entered a proposed margin. Retry once without cropping."""


def _limit_process() -> None:
    if sys.platform in ("darwin", "linux"):
        import resource

        # Allow one full pass plus a retry if the picture changes at the end.
        for kind, cap in ((resource.RLIMIT_FSIZE, MAX_PREVIEW_BYTES), (resource.RLIMIT_CPU, 300)):
            soft, hard = resource.getrlimit(kind)
            if soft == resource.RLIM_INFINITY or soft > cap:
                resource.setrlimit(kind, (cap, hard))


def _peak_mb() -> float | None:
    if sys.platform in ("darwin", "linux"):
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(peak / (1024**2 if sys.platform == "darwin" else 1024), 2)
    return None


def _check_size(width: int, height: int) -> None:
    if min(width, height) < 2 or max(width, height) > 4096 or width * height > MAX_PIXELS:
        raise Rejected("limit")


def _frames(
    source: InputContainer, video: av.VideoStream, *, from_start: bool = True
) -> Iterator[tuple[int, av.VideoFrame]]:
    previous = None
    packets = discarded = presented = 0
    for count, packet in enumerate(source.demux(video)):
        if count > 2 * MAX_FRAMES + 64:
            raise Rejected("limit")
        if packet.is_corrupt or (packet.size and packet.pts is None):
            raise Rejected("decode")
        if packet.size:
            packets += 1
            discarded += int(packet.is_discard)
        for frame in packet.decode():
            _check_size(frame.width, frame.height)
            pts = frame.pts
            if (
                frame.is_corrupt
                or frame.decode_error_flags
                or frame.time_base != video.time_base
                or pts is None
                or (previous is not None and pts <= previous)
            ):
                raise Rejected("decode")
            previous = pts
            presented += 1
            yield pts, frame

    # The MOV index follows edits, whereas video.frames includes samples before
    # the edit. The decoder also consumes flagged preroll without presenting it.
    if from_start and (packets < len(video.index_entries) or presented != packets - discarded):
        raise Rejected("decode")


def _window(
    decoded: Iterator[tuple[int, av.VideoFrame]], template: av.VideoFrame, begin: int, end: int
) -> Iterator[tuple[int, av.VideoFrame]]:
    count = 0
    for index, (stamp, frame) in enumerate(decoded):
        if stamp >= end:
            break
        if stamp < begin:
            if index >= MAX_FRAMES:
                raise Rejected("limit")
            continue
        if count >= MAX_FRAMES:
            raise Rejected("limit")
        if (frame.width, frame.height, frame.rotation, frame.format.name) != (
            template.width,
            template.height,
            template.rotation,
            template.format.name,
        ):
            raise Rejected("unsupported")
        count += 1
        yield stamp, frame


def _letterbox(
    frame: av.VideoFrame, sar: float, check: tuple[int, int] | None = None
) -> tuple[int, int]:
    """Look for two near-black margins around a wide broadcast, in coded pixels."""
    if frame.format.name not in ("yuv420p", "yuvj420p", "yuv420p10le"):
        return (0, 0)
    try:
        import numpy as np
    except ImportError:  # Standalone PyAV previews still work without analysis dependencies.
        return (0, 0)

    plane = frame.planes[0]
    ten_bit = frame.format.name == "yuv420p10le"
    # Read the luma plane directly. Skip row padding and sample about 256 columns.
    pixels = np.frombuffer(plane, dtype="<u2" if ten_bit else "u1")
    stride = plane.line_size // pixels.itemsize
    pixels = pixels.reshape(frame.height, stride)[:, : frame.width : max(1, frame.width // 256)]

    def margin(rows, expected):
        # A few bright controls or a thin seek bar can appear on the dark background.
        depth = expected or frame.height // 5
        # Dark translucent player gradients may sit above nominal video black.
        bright = (rows[:depth] > (192 if ten_bit else 48)).mean(axis=1)
        if expected:
            if bright.mean() > 0.08 or bright[-2:].max() > 0.3:
                raise ChangedBorders
            return expected
        # Require a sustained transition across the picture, not isolated UI elements.
        if depth < 12:
            return 0
        runs = np.convolve((bright > 0.3).astype("i"), np.ones(6, dtype="i"), "valid")
        edges = np.flatnonzero(runs == 6)
        if not edges.size:
            return 0
        edge = int(edges[0])
        # Back up over partially shaded picture rows to the last quiet margin row.
        while edge and bright[edge - 1] > 0.08:
            edge -= 1
        if edge < max(6, frame.height // 100) or bright[:edge].mean() > 0.08:
            return 0
        return edge - edge % 2  # Keep chroma aligned, rounding toward the border.

    top = margin(pixels, check[0] if check else 0)
    bottom = margin(pixels[::-1], check[1] if check else 0)
    if (
        not top
        or not bottom
        or abs(frame.width * sar / (frame.height - top - bottom) - 16 / 9) > 0.02
    ):
        return (0, 0)
    return top, bottom


def _filters(frame: av.VideoFrame, sar: float, top: int, bottom: int) -> tuple[Graph, int, int]:
    """Scale once and bake quarter turns into pixels. Strip side data, including captions."""
    rotation = frame.rotation
    matrix = frame.side_data.get("DISPLAYMATRIX")
    if matrix is not None:
        a, b, _, c, d, *_ = struct.unpack("=9i", bytes(matrix))
        if a * d - b * c <= 0:  # Reflections need more than a rotation.
            raise Rejected("unsupported")
    if rotation % 90:
        raise Rejected("unsupported")
    active_height = frame.height - top - bottom
    display = (frame.width * sar, active_height)
    scale = min(1, 1280 / max(display))
    width, height = (max(2, 2 * round(n * scale / 2)) for n in display)
    graph = Graph()
    graph.threads = 2
    nodes = [graph.add_buffer(template=frame)]
    if top or bottom:
        nodes.append(graph.add("crop", f"{frame.width}:{active_height}:0:{top}"))
    nodes.extend(
        [
            graph.add("scale", f"{width}:{height}"),
            graph.add("setsar", "1"),
            graph.add("format", "pix_fmts=yuv420p"),
        ]
    )
    if abs(rotation) == 90:
        nodes.append(graph.add("transpose", "clock" if rotation < 0 else "cclock"))
        width, height = height, width
    elif abs(rotation) == 180:
        nodes.extend((graph.add("hflip"), graph.add("vflip")))
    graph.link_nodes(*nodes, graph.add("sidedata", "mode=delete"), graph.add("buffersink"))
    graph.configure()
    return graph, width, height


NEARBY = 30  # steps examined on each side of a long one


def gap_indices(pts, clock):
    """Recognise repeated short frame durations in variable-rate recordings."""
    intervals = [b - a for a, b in pairwise(pts)]
    if not intervals:
        return []
    typical = median(intervals)
    duration = sum(intervals)
    recurring = {
        step for step, count in Counter(intervals).items()
        if count >= 10 and count * step >= duration / 10
        and step <= typical * 2 and step * clock <= 0.05
    }
    # A long step is ordinary only if both neighbouring stretches step nearly as
    # long, as in an uneven screen recording. A slower section elsewhere in the
    # clip cannot excuse it. Neighbours that are drops themselves cannot vouch for
    # one, so a quartile past that, or past 50 ms, leaves the median in charge.
    def usual(nearby):
        upper = sorted(nearby)[(len(nearby) - 1) * 3 // 4]
        return upper if upper <= typical * 1.5 and upper * clock <= 0.05 else typical

    gaps = []
    for n, step in enumerate(intervals):
        if step <= 1.5 * typical or step in recurring:
            continue
        sides = intervals[max(0, n - NEARBY):n], intervals[n + 1:n + 1 + NEARBY]
        if step > 1.5 * min((usual(side) for side in sides if side), default=typical):
            gaps.append(n + 1)
    return gaps


def _preview(job: Path, source: InputContainer, start: int, *, crop: bool) -> dict:
    # The MOV demuxer also reads 3GP and still-image containers.
    brand = source.metadata.get("major_brand", "")
    if not brand.startswith(("iso", "mp4", "avc1", "qt  ", "M4V ", "MSNV")):
        raise Rejected("unsupported")
    videos = [v for v in source.streams.video if not v.disposition & v.disposition.attached_pic]
    if len(videos) != 1 or videos[0].name not in {"h264", "hevc", "mpeg4"}:
        raise Rejected("unsupported")
    video = videos[0]
    _check_size(video.cctx.width, video.cctx.height)
    video.cctx.thread_count = 2
    video.cctx.options = {"max_pixels": str(MAX_PIXELS), "err_detect": "explode"}
    clock = video.time_base
    if clock.numerator != 1 or clock.denominator <= 0:
        raise Rejected("unsupported")

    # Anchor to actual presentation, not the container start or nominal frame rate.
    decoded = _frames(source, video)
    first = next(decoded, None)
    if first is None:
        raise Rejected("invalid")
    origin, template = first
    sar = video.sample_aspect_ratio
    begin = origin + start * clock.denominator
    end = begin + WINDOW * clock.denominator
    if start:
        source.seek(begin, stream=video, backward=True)
        decoded = _frames(source, video, from_start=False)
    else:
        decoded = chain([first], decoded)

    selected = _window(decoded, template, begin, end)
    ratio = float(sar) if sar else 1
    top = bottom = 0
    if crop:
        sample = list(islice(selected, 3))
        if len(sample) == 3:
            margins = {_letterbox(frame, ratio) for _, frame in sample}
            if len(margins) == 1:
                top, bottom = margins.pop()
        # Exhausting the list iterator releases the high-resolution samples.
        selected = chain(iter(sample), selected)
        del sample
    graph, width, height = _filters(template, ratio, top, bottom)
    pts: list[int] = []
    progress = int((job / "progress.txt").read_text())
    final_ticks = 0
    # The index goes first. Chrome otherwise abandons its first request to fetch
    # it from the end, which shows as a failed media request.
    with av.open(
        job / "preview.mp4", "w", format="mp4", options={"movflags": "+faststart"}
    ) as output:
        # Preserve moving detail while leaving headroom under the 128 MiB file
        # limit. At 15 Mb/s a full minute plus one buffer is about 109 MiB.
        target = output.add_stream(
            "libx264",
            options={
                "preset": "veryfast",
                "crf": "18",
                "maxrate": "15000k",
                "bufsize": "15000k",
                "flags": "+frame_duration",
            },
        )
        target.cctx.width, target.cctx.height = width, height
        target.cctx.sample_aspect_ratio = 1
        target.cctx.pix_fmt = "yuv420p"
        target.cctx.thread_count = 2
        target.cctx.max_b_frames = 0
        target.time_base = target.cctx.time_base = clock
        for stamp, frame in selected:
            if top:
                _letterbox(frame, ratio, check=(top, bottom))
            pts.append(stamp)
            graph.vpush(frame)
            image = graph.vpull()
            image.time_base = clock
            image.pts = stamp - pts[0]
            image.pict_type = 0
            final_ticks = min(frame.duration, end - stamp)
            image.duration = final_ticks
            output.mux(target.encode(image))
            percent = (stamp - begin) * 99 // (end - begin)
            if percent > progress:
                progress = percent
                (job / "progress.txt").write_text(str(progress))
        if not pts:
            raise Rejected("start")
        if final_ticks <= 0:
            raise Rejected("decode")
        output.mux(target.encode())

    if (job / "preview.mp4").stat().st_size > MAX_PREVIEW_BYTES:
        raise Rejected("limit")

    # Check the muxed timeline without a second full decode. B-frames are disabled
    # in the preview, so packet order and presentation order must be identical.
    with av.open(job / "preview.mp4", format="mov") as preview:
        track = preview.streams.video[0]
        times = [p.pts * p.time_base for p in preview.demux(video=0) if p.pts is not None]
        expected = [(p - pts[0]) * clock for p in pts]
        if times != expected or track.duration is None:
            raise Rejected("decode")
        span = track.duration * track.time_base
        if span != (pts[-1] - pts[0] + final_ticks) * clock:
            raise Rejected("decode")

    gaps = gap_indices(pts, clock)
    ledger = {
        "time_base": str(clock),
        "origin_pts": origin,
        "pts": pts,
        "gap_indices": gaps,
        "sample_aspect_ratio": str(sar) if sar else None,
    }
    (job / "frames.json").write_text(json.dumps(ledger))
    return {
        "duration_ms": round(span * 1000),
        "width": width,
        "height": height,
        "source_width": template.width,
        "source_height": template.height,
        "crop": {"top": top, "bottom": bottom, "left": 0, "right": 0},
        "rotation": template.rotation,
        "frames": len(pts),
        "first_pts": pts[0],
        "last_pts": pts[-1],
        "time_base": str(clock),
        "gaps": len(gaps),
    }


def _run(job: Path, offset: str) -> None:
    started = monotonic()
    if not offset.isdecimal() or len(offset) > 3 or int(offset) > 600:
        raise Rejected("start")
    path = job / "source.mp4"
    if path.is_symlink() or not path.is_file():
        raise Rejected("invalid")
    if path.stat().st_size > MAX_BYTES:
        raise Rejected("limit")
    (job / "progress.txt").write_text("0")
    # Open a file handle ourselves. No protocol or external MOV data references.
    options = {
        "fflags": "-genpts+nofillin",
        "protocol_whitelist": "none",
        "enable_drefs": "0",
        "use_absolute_path": "0",
        "max_streams": "16",
        "max_pixels": str(MAX_PIXELS),
        "threads": "2",
        "err_detect": "explode",
    }

    def render(*, crop: bool):
        with path.open("rb") as handle:
            try:
                source = av.open(handle, "r", format="mov", options=options)
            except (OSError, ValueError) as exc:
                raise Rejected("invalid") from exc
            with source:
                return _preview(job, source, int(offset), crop=crop)

    try:
        report = render(crop=True)
    except ChangedBorders:
        report = None
    if report is None:
        # Release the first decoder's traceback before allocating another.
        report = render(crop=False)
    report["processing_ms"] = round((monotonic() - started) * 1000)
    report["peak_mb"] = _peak_mb()
    (job / "report.json").write_text(json.dumps(report))
    (job / "progress.txt").write_text("100")


def main() -> int:
    if len(sys.argv) != 3:
        return 1
    job = Path(sys.argv[1])
    try:
        av_logging.set_libav_level(-8)
        _limit_process()
        _run(job, sys.argv[2])
        return 0
    except Exception as exc:
        reason = str(exc) if isinstance(exc, Rejected) else "decode"
        with suppress(OSError):
            (job / "error.txt").write_text(reason)
        for name in ("preview.mp4", "frames.json", "report.json"):
            with suppress(OSError):
                (job / name).unlink()
        return 1


if __name__ == "__main__":
    sys.exit(main())
