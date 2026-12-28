"""Analyze the private preview and rejoin frames to the source clock, never to a roster."""

import json
import sys
from fractions import Fraction
from math import hypot
from pathlib import Path
from typing import TypedDict

import cv2 as cv
import numpy as np

from api.detection import Kits, Tracks, YoloX, graphic_ball, graphic_players, shirt_number
from api.pitch_vision import PitchMapper, project


def field_mask(hsv):
    grass = cv.inRange(hsv, (30, 42, 32), (95, 255, 255))
    contours, _ = cv.findContours(grass, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    field = cv.convexHull(max(contours, key=cv.contourArea))
    if cv.contourArea(field) < grass.size * 0.24:
        return None
    return cv.fillConvexPoly(np.zeros_like(grass), field, 1)


def observe(bgr, boxes, mask, kits, matrix, *, weak=False):
    height, width = mask.shape
    players, colours, reliable = [], [], []
    pitch_hue = kits.pitch_hue(bgr, mask)
    field = bgr[::12, ::12][mask[::12, ::12] > 0]
    pitch_value = int(np.median(field.max(axis=1))) if field.size else 255
    for x, y, w, h, score in boxes:
        u, v = x + w // 2, y + h - 1
        if not (
            0 <= x < x + w <= width
            and 0 <= y <= v < height
            and mask[v, u]
            and 0.012 * height < h < 0.42 * height
            and 0.14 < w / h < 1.3
        ):
            continue
        torso = bgr[y + h // 5 : y + 3 * h // 5, x + w // 5 : x + w - w // 5]
        # Sample the upper shirt, avoiding shorts in the wider digit crop.
        colour, clear = kits.sample(torso[: h // 2 - h // 5], pitch_hue, pitch_value)
        colours.append(colour)
        reliable.append(clear)
        players.append(
            dict(
                x=x,
                y=y,
                w=w,
                h=h,
                score=score,
                shirt=None if weak else shirt_number(torso),
                pitch=project(matrix, u, v),
            )
        )
    teams = kits.classify(colours, reliable)
    for p, team, clear in zip(players, teams, reliable, strict=True):
        p["team"] = team if clear else None
    return players, teams, [c if ok else None for c, ok in zip(colours, reliable, strict=True)]


def ball_observation(boxes, mask, last, ms):
    """Only accept measurements. A short history disambiguates nearby candidates."""
    candidates = []
    for x, y, w, h, score in boxes:
        u, v = x + w // 2, y + h // 2
        if not (mask[v, u] and 0.5 <= w / h <= 2 and max(w, h) < mask.shape[1] * 0.05):
            continue
        distance = 0
        if last and ms - last[0] <= 200:
            distance = hypot(u - last[1], v - last[2]) / mask.shape[1]
            if distance > 0.025 + 0.001 * (ms - last[0]):
                continue
        candidates.append((score - distance, u, v, score))
    candidates.sort(reverse=True)
    if not candidates or len(candidates) > 1 and candidates[0][0] - candidates[1][0] < 0.08:
        return None
    _, u, v, score = candidates[0]
    return dict(x=u, y=v, score=score)


def changed_view(previous, current, old_matrix, matrix, shape, tracks, ms):
    """Two grass-dominated views can have nearly identical colour histograms."""
    height, width = shape
    if matrix is not None and old_matrix is not None:
        probes = [(width * u, height / 2) for u in (0.25, 0.5, 0.75)]
        for x, y in probes:
            before, after = project(old_matrix, x, y), project(matrix, x, y)
            if before and after and hypot(after[0] - before[0], after[1] - before[1]) > 6:
                return True
    if min(len(previous), len(current)) < 4:
        return False
    # Reset even a plausible local match if most of the formation jumped.
    matches = sum(
        any(hypot(p["x"] - q["x"], p["y"] - q["y"]) < max(6, q["h"] * 0.7)
            for q in previous)
        for p in current
    )
    return matches < 0.4 * len(current) and not tracks.consistent_pan(current, ms)


class Frame(TypedDict):
    ms: int
    pts: int
    gap: bool
    cut: bool
    calibrated: bool
    players: list[dict]
    ball: dict | None


class Scene:
    def __init__(self, detector):
        self.detector = detector
        self.tracks = Tracks()
        self.kits = Kits()
        self.thumb = None
        self.previous = None
        self.reset()

    def reset(self):
        self.tracks.last.clear()
        self.kits.support.clear()
        self.kits.alternates.clear()
        self.mapper = PitchMapper()
        self.ball = None
        self.players = []
        self.matrix = None

    def frame(self, image, ms, pts, gap, reserve=None) -> Frame:
        thumb = cv.resize(image, (48, 27), interpolation=cv.INTER_AREA)
        cut = self.thumb is not None and cv.absdiff(thumb, self.thumb).mean() > 32
        self.thumb = thumb
        hsv = cv.cvtColor(image, cv.COLOR_BGR2HSV)
        field = field_mask(hsv)
        if self.previous is not None and ms - self.previous > 150:
            gap = True
        self.previous = ms
        if cut or gap or field is None:
            self.reset()
        matrix, players, ball = None, [], None
        if field is not None:
            weak = []
            if self.detector is None:
                boxes, balls = graphic_players(hsv), graphic_ball(image)
            else:
                boxes, balls = self.detector.detect(
                    image, reserve=weak if reserve is not None else None
                )
            # A close-up is not a calibrated wide view, even if the grass fills it.
            if any(h > image.shape[0] * 0.5 for _, _, _, h, _ in boxes):
                self.reset()
            else:
                matrix = self.mapper.update(image)
                players, candidates, samples = observe(image, boxes, field, self.kits, matrix)
                if changed_view(self.players, players, self.matrix, matrix, field.shape,
                                self.tracks, ms):
                    self.reset()
                    cut = True
                self.players, self.matrix = players, matrix
                self.tracks.update(players, ms)
                self.kits.confirm(players, candidates, ms)
                self.kits.confirm_colours(players, samples)
                if reserve is not None and weak and self.kits.centres is not None:
                    # Keep weak readings out of palette learning, tracking and OCR review.
                    # The field hull can include boards. Require actual turf
                    # beside the lower legs before promoting a weak box.
                    on_grass = []
                    for box in weak:
                        x, y, w, h, _ = box
                        feet = hsv[y + h - h // 3:y + h, max(0, x - w):x + 2 * w]
                        if not feet.size:
                            continue
                        turf = cv.inRange(feet, (30, 42, 32), (95, 255, 255))
                        if cv.countNonZero(turf) >= 0.3 * turf.size:
                            on_grass.append(box)
                    candidates, _, _ = observe(
                        image, on_grass, field, self.kits, matrix, weak=True
                    )
                    reserve.extend(candidates[:12])
                ball = ball_observation(balls, field, self.ball, ms)
                if ball:
                    self.ball = (ms, ball["x"], ball["y"])
        return Frame(
            ms=ms,
            pts=pts,
            gap=gap,
            cut=bool(cut),
            calibrated=matrix is not None,
            players=players,
            ball=ball,
        )


def recover(frames, reserves):
    """Recheck weaker measurements only inside a short, already associated gap."""
    def close(a, b):
        return hypot(a["x"] + a["w"] / 2 - b["x"] - b["w"] / 2,
                     a["y"] + a["h"] / 2 - b["y"] - b["h"] / 2) <= 0.68 * min(a["h"], b["h"])

    last = {}
    proposals = []
    claimed, contested = set(), set()
    for i, frame in enumerate(frames):
        if frame["cut"] or frame["gap"] or not frame["players"]:
            last.clear()
        for p in frame["players"]:
            prior = last.get(p["id"])
            last[p["id"]] = (i, p)
            if prior is None:
                continue
            j, a = prior
            dt = frame["ms"] - frames[j]["ms"]
            h = min(a["h"], p["h"])
            if (j == i - 1 or not 0 < dt <= 180 or not close(a, p)
                    or max(a["h"], p["h"]) > 1.25 * h
                    or (a["team"] and p["team"] and a["team"] != p["team"])):
                continue
            team = a["team"] or p["team"]
            additions = []
            previous = a
            for k in range(j + 1, i):
                t = (frames[k]["ms"] - frames[j]["ms"]) / dt
                x = (1 - t) * (a["x"] + a["w"] / 2) + t * (p["x"] + p["w"] / 2)
                y = (1 - t) * (a["y"] + a["h"] / 2) + t * (p["y"] + p["h"] / 2)

                def distance(q, x=x, y=y):
                    return hypot(q["x"] + q["w"] / 2 - x, q["y"] + q["h"] / 2 - y)

                if any(distance(q) < 0.4 * h for q in frames[k]["players"]):
                    break
                nearby = [q for q in reserves[k] if 0.8 * h <= q["h"] <= 1.25 * h
                          and distance(q) < 0.2 * h]
                if len(nearby) != 1:
                    break
                q = nearby[0]
                if not close(previous, q) or (team and q["team"] and q["team"] != team):
                    break
                previous = q
                team = team or q["team"]
                if id(q) in claimed:
                    contested.add(id(q))
                claimed.add(id(q))
                additions.append((k, q))
            else:
                if close(previous, p):
                    proposals.append((p["id"], additions))

    # Resolve competing returns before writing, independent of detection order.
    for track, additions in proposals:
        if not any(id(q) in contested for _, q in additions):
            for k, q in additions:
                # Weak colour can veto a match, never vote for a kit.
                frames[k]["players"].append(dict(q, id=track, team=None, recovered=True))


def analyze(job: Path, demo: bool):
    cv.setNumThreads(4)
    ledger = json.loads((job / "frames.json").read_text())
    clock = Fraction(ledger["time_base"])
    pts = ledger["pts"]
    gaps = set(ledger["gap_indices"])
    scene = Scene(None if demo else YoloX())
    frames = []
    reserves = []
    # Use a single FFmpeg binding in this subprocess. Only open the re-encoded
    # private preview. Check each decoded presentation time against the ledger.
    video = cv.VideoCapture(str(job / "preview.mp4"), cv.CAP_FFMPEG)
    try:
        for n, stamp in enumerate(pts):
            ok, image = video.read()
            relative = (stamp - pts[0]) * clock
            # Match browser Math.round at half milliseconds, e.g. 30 frames at 59.94 Hz.
            ms = int(relative * 1000 + Fraction(1, 2))
            actual = video.get(cv.CAP_PROP_POS_MSEC)
            if (
                not ok
                or not abs(actual - float(relative * 1000)) < 0.01
                or (frames and ms <= frames[-1]["ms"])
            ):
                raise ValueError("Timeline mismatch")
            reserves.append([])
            frames.append(scene.frame(image, ms, stamp, n in gaps, reserves[-1]))
            if n % 10 == 0:
                (job / "vision-progress.txt").write_text(str((n + 1) * 99 // len(pts)))
        if not frames or video.read()[0]:
            raise ValueError("Incomplete ledger")
        if not demo:
            recover(frames, reserves)
        result = dict(
            state="ready",
            progress=100,
            width=int(video.get(cv.CAP_PROP_FRAME_WIDTH)),
            height=int(video.get(cv.CAP_PROP_FRAME_HEIGHT)),
            palette=scene.kits.palette(),
            frames=frames,
            time_base=ledger["time_base"],
            method="OpenCV · synthetic" if demo else "YOLOX + OpenCV",
        )
    finally:
        video.release()
    result["scoreboard"] = None
    if not demo:
        try:
            from api.scoreboard import read_scoreboard
        except ImportError:
            pass  # Optional Pillow dependency missing. Preserve the measured observations.
        else:
            result["scoreboard"] = read_scoreboard(job / "preview.mp4")
    (job / "vision.json").write_text(json.dumps(result, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    analyze(Path(sys.argv[1]), sys.argv[2] == "demo")
