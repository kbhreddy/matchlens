"""Analyze the private preview and rejoin frames to the source clock, never to a roster."""

import json
import os
import sys
from collections import defaultdict, deque
from fractions import Fraction
from math import hypot
from pathlib import Path
from typing import TypedDict

import cv2 as cv
import numpy as np

from api.association import assign, stitch, torso
from api.ball_tracking import BallTrack
from api.camera_motion import CameraMotion
from api.detection import Kits, LabKits, Tracks, YoloX, graphic_ball, graphic_players, shirt_number
from api.pitch_vision import PitchMapper, project
from api.player_detector import (
    WEIGHTS,
    RFDetrPeople,
    SplitDetector,
    _iou,
    selected,
    without_body_crops,
)
from api.track_kits import split_tracklets, vote_kits


def field_mask(hsv):
    grass = cv.inRange(hsv, (30, 42, 32), (95, 255, 255))
    contours, _ = cv.findContours(grass, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    field = cv.convexHull(max(contours, key=cv.contourArea))
    if cv.contourArea(field) < grass.size * 0.24:
        return None
    return cv.fillConvexPoly(np.zeros_like(grass), field, 1)


# A lying body is about as long as the same player standing. The margin covers
# foreshortening and depth. Below four upright players there is no wide view to
# compare against, so close-up limbs stay rejected.
LYING_LENGTH = 0.5, 1.5
LYING_NEEDS = 4
LYING_LINK = 0.3


def observe(bgr, boxes, mask, kits, matrix, *, weak=False):
    height, width = mask.shape
    players, colours, reliable = [], [], []
    pitch_hue = kits.pitch_hue(bgr, mask)
    field = bgr[::12, ::12][mask[::12, ::12] > 0]
    pitch_value = int(np.median(field.max(axis=1))) if field.size else 255
    usable = [
        (x, y, w, h, score)
        for x, y, w, h, score in boxes
        if 0 <= x < x + w <= width
        and 0 <= y <= y + h - 1 < height
        and mask[y + h - 1, x + w // 2]
        and 0.012 * height < h < 0.42 * height
        and 0.14 < w / h
    ]
    upright = [h for _, _, w, h, _ in usable if w / h < 1.3]
    # Reserve readings stay upright only.
    body = None if weak or len(upright) < LYING_NEEDS else float(np.median(upright))
    for x, y, w, h, score in usable:
        u, v = x + w // 2, y + h - 1
        lying = w / h >= 1.3
        # A box cut off by the frame is wide because part of the player is missing.
        edge = 0.01 * height
        whole = edge < x and x + w < width - edge and edge < y and y + h < height - edge
        if lying and not (whole and body and LYING_LENGTH[0] <= w / body <= LYING_LENGTH[1]):
            continue
        torso = bgr[y + h // 5 : y + 3 * h // 5, x + w // 5 : x + w - w // 5]
        # Sample the upper shirt, avoiding shorts in the wider digit crop.
        # A horizontal box has no shirt there and its lower edge is not the feet.
        colour, clear = (
            (None, False) if lying
            else kits.sample(torso[: h // 2 - h // 5], pitch_hue, pitch_value)
        )
        colours.append(colour)
        reliable.append(clear)
        players.append(
            dict(
                x=x,
                y=y,
                w=w,
                h=h,
                score=score,
                shirt=None if weak or lying else shirt_number(torso),
                pitch=None if lying else project(matrix, u, v),
            )
        )
        if lying:
            players[-1]["lying"] = True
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
        candidates.append((score - distance, u, v, score, max(w, h) / 2))
    candidates.sort(reverse=True)
    if not candidates or len(candidates) > 1 and candidates[0][0] - candidates[1][0] < 0.08:
        return None
    _, u, v, score, radius = candidates[0]
    return dict(x=u, y=v, score=score, radius=radius)


def changed_view(previous, current, old_matrix, matrix, shape, tracks, ms, affine=None):
    """Two grass-dominated views can have nearly identical colour histograms."""
    height, width = shape
    if matrix is not None and old_matrix is not None:
        probes = [(width * u, height / 2) for u in (0.25, 0.5, 0.75)]
        for x, y in probes:
            u, v = (x, y) if affine is None else affine @ [x, y, 1.]
            before, after = project(old_matrix, x, y), project(matrix, u, v)
            if before and after and hypot(after[0] - before[0], after[1] - before[1]) > 6:
                return True
    if min(len(previous), len(current)) < 4:
        return False
    # Reset even a plausible local match if most of the formation jumped.
    def aligned(q):
        x, y = q["x"], q["y"]
        if affine is not None:
            x, y = affine @ [x, y, 1.]
        return x, y, q["h"]

    predicted = [aligned(q) for q in previous]
    matches = sum(
        any(hypot(p["x"] - x, p["y"] - y) < h * 0.7 for x, y, h in predicted)
        for p in current
    )
    return matches < 0.4 * len(current) and not tracks.consistent_pan(current, ms)


def hard_cut(change, recent, previous, current):
    """A camera switch moves the colour mix in one frame; a pan or a fade does not.

    Looks only at pixels, so it behaves the same with any person detector.
    """
    return bool(
        change > 15
        and change >= 4 * max(1.0, float(np.median(recent)) if recent else 1.0)
        and cv.compareHist(previous, current, cv.HISTCMP_BHATTACHARYYA) > 0.3
    )


def attach_lying(frames):
    """Add lying boxes after upright tracking, which must never see them.

    Their height, shirt patch and position are not those of an upright player.
    Boxes that overlap one to one in adjacent frames form a chain. A chain takes
    an upright ID only if exactly one box just before it, or failing that just
    after it, overlaps and that ID is absent while the chain lasts. Chains that
    claim one ID for the same frame all get their own instead.
    """
    def box(p):
        return p["x"], p["y"], p["w"], p["h"]

    def overlapping(p, others):
        return [q for q in others if _iou(box(p), box(q)) >= LYING_LINK]

    def joined(a, b):
        return 0 <= a < b < len(frames) and not (
            frames[b]["cut"] or frames[b]["gap"]
        )

    lying = [frame.pop("lying", []) for frame in frames]
    chains, open_ = [], {}
    for i, boxes in enumerate(lying):
        before = lying[i - 1] if joined(i - 1, i) else []
        current = {}
        for j, p in enumerate(boxes):
            found = overlapping(p, before)
            if len(found) == 1 and len(overlapping(found[0], boxes)) == 1:
                chain = open_[next(k for k, q in enumerate(before) if q is found[0])]
            else:
                chains.append(chain := [])
            chain.append((i, p))
            current[j] = chain
        open_ = current

    # Only upright boxes are evidence, never a lying box added by this function.
    # Every claim is collected before any ID is given, so list order cannot decide.
    upright = [list(f["players"]) for f in frames]
    next_id = max((p["id"] for f in upright for p in f), default=0)
    chains.sort(key=lambda chain: (chain[0][0], box(chain[0][1])))
    claims = []
    for chain in chains:
        first, last = chain[0][0], chain[-1][0]
        used = {p["id"] for i, _ in chain for p in upright[i]}
        track = None
        for edge, (i, p) in ((first - 1, chain[0]), (last + 1, chain[-1])):
            if not joined(min(i, edge), max(i, edge)):
                continue
            found = overlapping(p, upright[edge])
            if (
                len(found) == 1
                and len(overlapping(found[0], lying[i])) == 1
                and found[0]["id"] not in used
            ):
                track = found[0]["id"]
                break
        claims.append((track, first, last))
    for n, (chain, (track, first, last)) in enumerate(zip(chains, claims, strict=True)):
        # Two boxes on screen together cannot both be one player. Neither is chosen.
        contested = any(
            m != n and other == track and start <= last and first <= end
            for m, (other, start, end) in enumerate(claims)
        )
        if track is None or contested:
            next_id += 1
            track = next_id
        for i, p in chain:
            frames[i]["players"].append(dict(p, id=track, lab_team=None))


class Frame(TypedDict):
    ms: int
    pts: int
    gap: bool
    cut: bool
    calibrated: bool
    players: list[dict]
    lying: list[dict]
    ball: dict | None


class Scene:
    def __init__(self, detector):
        self.detector = detector
        self.ball_track = BallTrack()
        self.tracks = Tracks()
        self.boundaries = set()
        self.transforms = {}
        self.camera = CameraMotion()
        self.kits = Kits()
        self.shirts = LabKits()
        self.thumb = None
        self.colours = None
        self.changes = deque(maxlen=12)
        self.previous = None
        self.reset()

    def finish_shot(self):
        self.boundaries.update(stitch(self.tracks.runs, self.tracks.fallback))

    def reset(self):
        self.finish_shot()
        self.tracks.reset()
        self.camera.reset()
        self.kits.support.clear()
        self.kits.alternates.clear()
        self.mapper = PitchMapper()
        self.ball = None
        self.players = []
        self.bodies = []
        self.matrix = None

    def frame(self, image, ms, pts, gap, reserve=None) -> Frame:
        thumb = cv.resize(image, (48, 27), interpolation=cv.INTER_AREA)
        change = 0.0 if self.thumb is None else float(cv.absdiff(thumb, self.thumb).mean())
        self.thumb = thumb
        hsv = cv.cvtColor(image, cv.COLOR_BGR2HSV)
        colours = cv.calcHist([hsv], [0, 1], None, [30, 32], [0, 180, 0, 256])
        cv.normalize(colours, colours, 1, 0, cv.NORM_L1)
        cut = change > 32 or (
            self.colours is not None and hard_cut(change, self.changes, self.colours, colours)
        )
        if self.colours is not None:
            self.changes.append(change)
        self.colours = colours
        field = field_mask(hsv)
        if self.previous is not None and ms - self.previous > 150:
            gap = True
        self.previous = ms
        if cut or gap or field is None:
            self.reset()
        matrix, players, ball, lying = None, [], None, []
        weak = []
        if self.detector is not None:
            boxes, balls = self.detector.detect(
                image, reserve=weak if reserve is not None else None
            )
            self.ball_track.observe(image, balls, ms, boxes)
        elif field is not None:
            boxes, balls = graphic_players(hsv), graphic_ball(image)
        else:
            boxes, balls = [], []
        if field is not None:
            # A close-up is not a calibrated wide view, even if the grass fills it.
            if any(h > image.shape[0] * 0.5 for _, _, _, h, _ in boxes):
                self.reset()
            else:
                matrix = self.mapper.update(image)
                players, candidates, samples = observe(image, boxes, field, self.kits, matrix)
                # Keep lying boxes away from motion, tracking and kit evidence.
                upright = [i for i, p in enumerate(players) if not p.get("lying")]
                lying = [p for p in players if p.pop("lying", False)]
                players = [players[i] for i in upright]
                candidates = [candidates[i] for i in upright]
                samples = [samples[i] for i in upright]
                affine = self.camera.update(image, players)
                if changed_view(self.players, players, self.matrix, matrix, field.shape,
                                self.tracks, ms, affine):
                    self.reset()
                    affine = self.camera.update(image, players)
                    cut = True
                bodies = players
                if isinstance(self.detector, SplitDetector):
                    bodies = []
                    players, candidates, samples = without_body_crops(
                        players, candidates, samples, self.bodies, bodies, ms
                    )
                self.players, self.bodies, self.matrix = players, bodies, matrix
                features = [torso(image, p) for p in players]
                self.transforms[ms] = self.tracks.update(players, ms, features, affine)
                self.kits.confirm(players, candidates, ms)
                self.kits.confirm_colours(players, samples)
                if self.detector is not None:
                    for p, label in zip(players, self.shirts.classify(samples), strict=True):
                        p["lab_team"] = label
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
            lying=lying,
            ball=ball,
        )


def _weak_cost(left, right, fraction, players, candidates, edges):
    """Score real reserves against both strong boundaries of a missing interval."""

    def centre(p):
        return p["x"] + p["w"] / 2, p["y"] + p["h"] / 2

    a, b = centre(left), centre(right)
    x, y = (u + (v - u) * fraction for u, v in zip(a, b, strict=True))
    h = left["h"] + (right["h"] - left["h"]) * fraction
    team = left["team"] or right["team"]

    def competes(other, u, v):
        cx, cy = centre(other)
        separation = hypot(u - cx, v - cy) / h
        if separation >= 0.4:
            return False
        if separation < 0.2 or not team or other["team"] in (team, None):
            return True
        # Overlap is supported only if both flanks independently locate
        # the opponent, and both centres favour their own trajectories.
        anchors = [next((r for r in edge if r["id"] == other["id"]), None) for edge in edges]
        if any(r is None or r["team"] != other["team"] for r in anchors):
            return True
        first, last = map(centre, anchors)
        ox, oy = (s + (e - s) * fraction for s, e in zip(first, last, strict=True))
        return hypot(u - x, v - y) >= hypot(u - ox, v - oy) or hypot(cx - ox, cy - oy) >= hypot(
            cx - x, cy - y
        )

    costs = np.full(len(candidates), np.inf)
    for j, q in enumerate(candidates):
        u, v = centre(q)
        if team and q["team"] and team != q["team"]:
            continue
        if any(competes(other, u, v) for other in players):
            continue
        costs[j] = hypot(x - u, y - v) / (0.3 * h) + 1.8 * abs(q["h"] / h - 1)
    return costs


def _stabilized(players, matrix):
    """Project centres and sizes for assignment only. Preserve original list order."""
    if matrix is None:
        return players
    scale = hypot(matrix[0, 0], matrix[1, 0])
    result = []
    for p in players:
        x, y = matrix @ [p["x"] + p["w"] / 2, p["y"] + p["h"] / 2, 1.0]
        w, h = p["w"] * scale, p["h"] * scale
        result.append(dict(p, x=x - w / 2, y=y - h / 2, w=w, h=h))
    return result


def recover(frames, reserves, boundaries=(), transforms=None):
    """Second assignment stage. Weak boxes cannot start tracks or vote on kits."""
    last = {}
    requests = defaultdict(list)
    strong, weak_boxes = [], []
    for i, frame in enumerate(frames):
        matrix = transforms.get(frame["ms"]) if transforms else None
        strong.append(_stabilized(frame["players"], matrix))
        weak_boxes.append(_stabilized(reserves[i], matrix))
        if frame["cut"] or frame["gap"] or not frame["players"]:
            last.clear()
        for p in strong[i]:
            prior = last.get(p["id"])
            last[p["id"]] = i, p
            if prior is None or (frame["ms"], p["id"]) in boundaries:
                continue
            j, a = prior
            dt = frame["ms"] - frames[j]["ms"]
            h = min(a["h"], p["h"])
            if (
                j == i - 1
                or not 0 < dt <= 250
                or max(a["h"], p["h"]) > 1.4 * h
                or (a["team"] and p["team"] and a["team"] != p["team"])
            ):
                continue
            displacement = hypot(
                a["x"] + a["w"] / 2 - p["x"] - p["w"] / 2, a["y"] + a["h"] / 2 - p["y"] - p["h"] / 2
            )
            if displacement > h * (0.55 + dt / 400):
                continue
            for k in range(j + 1, i):
                fraction = (frames[k]["ms"] - frames[j]["ms"]) / dt
                edges = strong[j], strong[i]
                costs = _weak_cost(a, p, fraction, strong[k], weak_boxes[k], edges)
                requests[k].append(((p["id"], j, i), costs))

    matched = defaultdict(list)
    for k, rows in requests.items():
        costs = np.array([row[1] for row in rows])
        for i, j in assign(costs):
            limit = costs[i, j] + 0.2
            if (costs[i] < limit).sum() != 1 or (costs[:, j] < limit).sum() != 1:
                continue
            matched[rows[i][0]].append((k, reserves[k][j]))
    for (track, start, end), boxes in matched.items():
        if len(boxes) != end - start - 1 or len({p["team"] for _, p in boxes if p["team"]}) > 1:
            continue
        for k, p in boxes:
            weak = dict(p, id=track, team=None, recovered=True)
            weak.pop("color", None)
            frames[k]["players"].append(weak)


def build_detector(environ):
    if selected(environ) == "yolox":
        return YoloX(), "YOLOX + OpenCV"
    people = RFDetrPeople(environ.get("MATCHLENS_RFDETR_WEIGHTS") or WEIGHTS)
    return SplitDetector(people, YoloX()), "RF-DETR Medium players + YOLOX ball + OpenCV"


def analyze(job: Path, demo: bool):
    cv.setNumThreads(4)
    ledger = json.loads((job / "frames.json").read_text())
    clock = Fraction(ledger["time_base"])
    pts = ledger["pts"]
    gaps = set(ledger["gap_indices"])
    detector, method = (None, "OpenCV · synthetic") if demo else build_detector(os.environ)
    scene = Scene(detector)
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
        scene.finish_shot()
        if not demo:
            def pictures():
                video.set(cv.CAP_PROP_POS_FRAMES, 0)
                for frame in frames:
                    ok, image = video.read()
                    if not ok or abs(video.get(cv.CAP_PROP_POS_MSEC) - frame["ms"]) > 0.51:
                        raise ValueError("Ball timeline mismatch")
                    yield image

            scene.ball_track.resolve(frames, pictures())
            recover(frames, reserves, scene.boundaries, scene.transforms)
            split_tracklets(frames)
            vote_kits(
                frames, video.get(cv.CAP_PROP_FRAME_WIDTH), video.get(cv.CAP_PROP_FRAME_HEIGHT)
            )
        attach_lying(frames)
        result = dict(
            state="ready",
            progress=100,
            width=int(video.get(cv.CAP_PROP_FRAME_WIDTH)),
            height=int(video.get(cv.CAP_PROP_FRAME_HEIGHT)),
            palette=(scene.kits if demo else scene.shirts).palette(),
            frames=frames,
            time_base=ledger["time_base"],
            method=method,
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
