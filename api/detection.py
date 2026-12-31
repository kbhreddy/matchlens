"""Pixel-only observations. Network confidence and visual fit are not accuracy measures."""

from collections import defaultdict
from functools import lru_cache
from hashlib import file_digest
from math import exp, hypot, inf
from pathlib import Path

import cv2 as cv
import numpy as np

from api.association import assign, difference, keep_established

MODEL = Path(__file__).resolve().parents[1] / "data/local/models/yolox.onnx"
DIGEST = "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"


class YoloX:
    """OpenCV Zoo YOLOX 2022nov, COCO people and sports balls, RGB letterbox."""

    def __init__(self):
        with MODEL.open("rb") as f:
            if file_digest(f, "sha256").hexdigest() != DIGEST:
                raise ValueError("Unexpected detector")
        self.net = cv.dnn.readNetFromONNX(str(MODEL))
        grids, strides = [], []
        for stride in (8, 16, 32):
            size = 640 // stride
            grids.append(np.indices((size, size))[::-1].reshape(2, -1).T)
            strides.extend([stride] * size**2)
        self.grid = np.vstack(grids)
        self.stride = np.array(strides)[:, None]

    def detect(self, bgr, *, reserve=None):
        height, width = bgr.shape[:2]
        scale = 640 / max(width, height)
        resized = cv.resize(bgr, (max(1, int(width * scale)), max(1, int(height * scale))))
        padded = np.full((640, 640, 3), 114, np.uint8)
        padded[: resized.shape[0], : resized.shape[1]] = resized
        self.net.setInput(cv.dnn.blobFromImage(padded, swapRB=True))
        raw = self.net.forward()[0]
        scores = raw[:, 4:5] * raw[:, [5, 37]]
        out = []
        for k, threshold in enumerate((0.10 if reserve is not None else 0.28, 0.18)):
            selected = scores[:, k] >= threshold
            pred = raw[selected]
            strides = self.stride[selected] / scale
            centres = (pred[:, :2] + self.grid[selected]) * strides
            sizes = np.exp(pred[:, 2:4]) * strides
            boxes = np.hstack((centres - sizes / 2, sizes)).round().astype(int)
            conf = scores[selected, k].tolist()
            keep = cv.dnn.NMSBoxes(boxes.tolist(), conf, threshold, 0.45)
            group = []
            for i in keep[:50]:
                x, y, w, h = boxes[i].tolist()
                x1, y1 = max(0, x), max(0, y)
                x2, y2 = min(x + w, width), min(y + h, height)
                if x2 > x1 and y2 > y1:
                    weak = k == 0 and conf[i] < 0.28
                    target = reserve if weak and reserve is not None else group
                    target.append((x1, y1, x2 - x1, y2 - y1, round(conf[i], 5 if weak else 3)))
            out.append(group)
        return out


def _components(mask):
    return cv.connectedComponentsWithStats(mask)[2][1:].tolist()


def graphic_players(hsv):
    """Compact kit regions for the stylised demo, whose sprites aren't real people."""
    white = cv.inRange(hsv, (0, 0, 180), (179, 90, 255))
    warm = cv.inRange(hsv, (0, 92, 154), (34, 255, 255)) | cv.inRange(
        hsv, (167, 92, 154), (179, 255, 255)
    )
    boxes = []
    for mask in (white, warm):
        torso = cv.morphologyEx(mask, cv.MORPH_OPEN, np.ones((4, 4), np.uint8))
        for x, y, w, h, area in _components(torso):
            if 6 <= w <= 15 and 6 <= h <= 14 and area >= 33:
                # Approximate the upright figure from its visible shirt.
                size = round(15 + y / 80)
                boxes.append(
                    (x + w // 2 - 7, y - 6, 12, size + 6, round(min(0.95, area / (w * h)), 3))
                )
    return boxes


@lru_cache(maxsize=1)
def _ball_pattern():
    # A bright round panel with a dark seam and rim in the animated sample.
    y, x = np.mgrid[-4:5, -4:5]
    r = x**2 + y**2
    template = np.where(r < 13, 235, np.where(r <= 20, 50, 101)).astype("uint8")
    template[x**2 + (y + 1) ** 2 <= 1] = 50
    return template


def graphic_ball(bgr):
    gray = cv.cvtColor(bgr, cv.COLOR_BGR2GRAY)
    match = cv.matchTemplate(gray, _ball_pattern(), cv.TM_CCOEFF_NORMED)
    _, best, _, (x, y) = cv.minMaxLoc(match)
    if best < 0.8:
        return []
    return [(x, y, 8, 8, round(best, 3))]


def _normal(mask):
    x, y, w, h = cv.boundingRect(mask)
    return cv.resize(mask[y : y + h, x : x + w], (16, 24), interpolation=cv.INTER_NEAREST) > 0


@lru_cache(maxsize=1)
def _glyphs():
    glyphs = []
    for font in (cv.FONT_HERSHEY_SIMPLEX, cv.FONT_HERSHEY_DUPLEX):
        for thick in (2, 3):
            for digit in range(10):
                img = np.zeros((40, 32), np.uint8)
                cv.putText(img, str(digit), (3, 32), font, 1.2, 255, thick)
                glyphs.append(_normal(img))
    return np.array(glyphs)


def shirt_number(torso):
    """Return a tentative one/two-digit reading only on sufficiently resolved patches."""
    height, width = torso.shape[:2]
    if height < 18 or width < 12:
        return None
    gray = cv.cvtColor(torso, cv.COLOR_BGR2GRAY)
    if np.ptp(gray) < 75:
        return None
    _, mask = cv.threshold(gray, 0, 255, cv.THRESH_BINARY | cv.THRESH_OTSU)
    if np.mean(mask) > 127:
        mask = cv.bitwise_not(mask)
    digits = sorted(
        (x, y, w, h)
        for x, y, w, h, a in _components(mask)
        if h >= max(12, 0.42 * height) and w >= 3 and a > 25
    )
    if not 1 <= len(digits) <= 2:
        return None
    result = 0
    for x, y, w, h in digits:
        if x == 0 or y == 0 or x + w == width or y + h == height or w > h:
            return None
        glyph = _normal(mask[y : y + h, x : x + w])
        delta = np.mean(_glyphs() != glyph, axis=(1, 2)).reshape(-1, 10).min(axis=0)
        first, second = np.argsort(delta)[:2]
        if delta[first] > 0.13 or delta[second] - delta[first] < 0.035:
            return None
        result = 10 * result + int(first)
    return result or None


class Kits:
    """Keep one clip palette, with separate evidence for each continuous track."""

    def __init__(self):
        self.centres = None
        self.support = {}
        self.alternates = {}
        self.swatches = []

    @staticmethod
    def _hex(bgr):
        return "#" + "".join(f"{round(float(v)):02x}" for v in bgr[::-1])

    def palette(self):
        if self.centres is None:
            return {}
        return {key: self._hex(c) for key, c in zip("AB", self.centres, strict=True)}

    def confirm_colours(self, players, samples):
        """A third shirt colour is evidence of appearance only, never a team or role."""
        if self.centres is None:
            return
        current = {}
        for player, colour in zip(players, samples, strict=True):
            if colour is None:
                continue
            track = player["id"]
            history, locked = self.alternates.get(track, ([], None))
            nearest = self.centres[np.argmin(np.linalg.norm(self.centres - colour, axis=1))]
            # A brighter, more saturated strip may share a team's hue. Require
            # more consecutive readings before overriding its display colour.
            similar = player["team"] or np.linalg.norm(nearest - colour) < 88
            if locked is not None and np.linalg.norm(locked - colour) < 55 and (
                not similar or colour.max() > nearest.max() + 18
            ):
                current[track] = (history, locked)
                player["color"] = self._hex(locked)
                continue
            if locked is not None:
                history = []
            if similar:
                if colour.max() < nearest.max() + 32 or np.ptp(colour) < np.ptp(nearest) + 18:
                    continue
            pale = np.ptp(colour) < 70 and colour.max() > 68
            if pale and (np.ptp(colour) > 25 or np.linalg.norm(nearest - colour) < 98):
                continue
            if any(np.linalg.norm(c - colour) > 55 for c in history):
                history = []
            history = [*history[-7:], colour]
            current[track] = (history, None)
            if len(history) < (8 if pale else 5 if similar else 3):
                continue
            # Reuse a measured swatch across shots, but recheck every new track.
            median = np.median(history, axis=0)
            swatch = next((s for s in self.swatches if np.linalg.norm(s - median) < 55), None)
            if swatch is None:
                swatch = median
                self.swatches.append(swatch)
            player["color"] = self._hex(swatch)
            current[track] = (history, swatch)
        self.alternates = current

    @staticmethod
    def pitch_hue(bgr, mask):
        # Estimate the dominant field hue cheaply from the current camera view.
        hsv = cv.cvtColor(bgr[::12, ::12], cv.COLOR_BGR2HSV)
        green = cv.inRange(hsv, (30, 42, 32), (95, 255, 255))
        field = hsv[..., 0][(green > 0) & (mask[::12, ::12] > 0)]
        return int(np.median(field)) if field.size else None

    @staticmethod
    def sample(torso, pitch_hue, pitch_value=255):
        # Narrow or moving figures can have more grass than shirt in the box.
        if not torso.size:
            return None, False
        hsv = cv.cvtColor(torso, cv.COLOR_BGR2HSV)
        # Distinct green shirts should survive on e.g. an olive pitch.
        low, high = (30, 95) if pitch_hue is None else (
            max(30, pitch_hue - 14), min(95, pitch_hue + 14)
        )
        # A bright shirt can share the hue of an olive pitch.
        grass = cv.inRange(hsv, (low, 42, 32), (high, 255, min(255, pitch_value + 65)))
        pixels = torso[grass == 0]
        if len(pixels) < max(6, grass.size * 0.08):
            return None, False
        return np.median(pixels, axis=0), len(pixels) >= grass.size * 0.2

    @staticmethod
    def neighbours(samples):
        return np.linalg.norm(samples[:, None] - samples, axis=2) < 55

    @staticmethod
    def separated(a, b):
        return np.linalg.norm(a - b) > 98

    def learn(self, colours):
        if self.centres is not None or len(colours) < 6:
            return
        samples = np.array(colours, dtype=float)
        neighbours = self.neighbours(samples)
        modes = []
        for i in np.argsort(-neighbours.sum(axis=1)):
            if neighbours[i].sum() < 3:
                break
            centre = np.median(samples[neighbours[i]], axis=0)
            if not modes or self.separated(centre, modes[0]):
                modes.append(centre)
            if len(modes) == 2:
                # BGR red minus blue orders cool to warm. Break ties by colour.
                self.centres = np.array(sorted(modes, key=lambda c: (c[2] - c[0], *c)))
                break

    def classify(self, colours, reliable=None):
        if reliable is None:
            reliable = [True] * len(colours)
        self.learn([c for c, ok in zip(colours, reliable, strict=True) if ok and c is not None])
        if self.centres is None:
            return [None] * len(colours)
        if not colours:
            return []
        samples = np.array([c if c is not None else [0, 0, 0] for c in colours], dtype=float)
        return self.match(colours, samples, self.centres)

    @staticmethod
    def match(colours, samples, centres):
        delta = samples[:, None] - centres
        # Downweight illumination changes for coloured kits. For black and
        # white kits, brightness itself is important evidence.
        coloured = np.ptp(centres, axis=1) > 35
        delta[:, coloured] -= 0.5 * delta[:, coloured].mean(axis=2, keepdims=True)
        distances = np.linalg.norm(delta, axis=2)
        hues = centres - centres.mean(axis=1, keepdims=True)
        observed = samples - samples.mean(axis=1, keepdims=True)
        teams = []
        for i, d in enumerate(distances):
            k = int(np.argmin(d))
            clear = colours[i] is not None and d[k] < 78 and abs(d[0] - d[1]) > 25
            if clear and coloured[k]:
                # Similar brightness alone could mistake an official for a player.
                radius = np.linalg.norm(observed[i]) * np.linalg.norm(hues[k])
                clear = np.ptp(samples[i]) >= 16 and observed[i] @ hues[k] > 0.8 * radius
            teams.append("AB"[k] if clear else None)
        return teams

    def confirm(self, players, weak, ms):
        """A small patch needs two recent clean matches and uninterrupted support."""
        current = {}
        for player, candidate in zip(players, weak, strict=True):
            track = player["id"]
            previous, count, last = self.support.get(track, (None, 0, 0))
            if team := player["team"]:
                current[track] = (team, count + 1 if team == previous else 1, ms)
            elif candidate and candidate == previous and count >= 2 and ms - last <= 150:
                player["team"] = candidate
                current[track] = (previous, count, last)
        self.support = current


def lab(colours):
    """OpenCV float conversion keeps CIE L* in [0, 100] and signed a*, b*."""
    bgr = np.asarray(colours, dtype=np.float32).reshape(-1, 1, 3) / 255
    return cv.cvtColor(bgr, cv.COLOR_BGR2Lab)[:, 0]


def distinct_kits(a, b):
    """Saturation alone cannot distinguish two shades of the same coloured shirt."""
    ca, cb = np.linalg.norm(a[1:]), np.linalg.norm(b[1:])
    distance2 = np.sum((a - b) ** 2)
    if min(ca, cb) >= 10:
        distance2 -= (ca - cb) ** 2
    return distance2 >= 10**2


def nearest_kit(distances):
    a, b = distances
    if min(a, b) > 25 or abs(a - b) < 10:
        return None
    return "A" if a < b else "B"


class LabKits(Kits):
    """Separate perceptual shirt evidence from online motion and recovery hints."""

    @staticmethod
    def neighbours(samples):
        points = lab(samples)
        return np.linalg.norm(points[:, None] - points, axis=2) < 10

    @staticmethod
    def separated(a, b):
        return distinct_kits(*lab([a, b]))

    @staticmethod
    def match(colours, samples, centres):
        points, centres = lab(samples), lab(centres)
        distances = np.linalg.norm(points[:, None] - centres, axis=2)
        teams = []
        for colour, point, row in zip(colours, points, distances, strict=True):
            team = nearest_kit(row) if colour is not None else None
            if team:
                hue = centres["AB".index(team), 1:]
                chroma = np.linalg.norm(hue)
                if chroma >= 10:
                    observed = point[1:]
                    length = np.linalg.norm(observed)
                    if length < 5 or observed @ hue < 0.8 * length * chroma:
                        team = None
            teams.append(team)
        return teams


def _pan(last, players, ms, *, strict=False):
    """Consensus camera translation from independent shirt matches in the previous sample."""
    if min(len(last), len(players)) < 4:
        return 0.0, 0.0
    recent = max(row[0] for row in last.values())
    anchors = [row for row in last.values() if row[0] == recent]
    if len(anchors) < 4 or ms - recent > 150:
        return 0.0, 0.0
    # Only accept a large displacement if several people agree. Nearby
    # duplicates cannot contribute multiple votes for the same player.
    votes = []
    for i, (_, x, y, _, _, team, h) in enumerate(anchors):
        for j, p in enumerate(players):
            if team and p["team"] and team != p["team"]:
                continue
            dx, dy = p["x"] + p.get("w", 0) / 2 - x, p["y"] - y
            if 0.75 < p["h"] / h < 1.35 and hypot(dx, dy) < 1.35 * h:
                votes.append((dx, dy, i, j, h))
    minimum = max(4, (len(anchors) + 1) // 2)
    if len(votes) < minimum:
        return 0.0, 0.0
    # Sample a bounded number of hypotheses even on crowded frames.
    best = []
    for dx, dy, *_ in votes[::1 + len(votes) // 24]:
        seen, used, group = set(), set(), []
        for x, y, i, j, h in votes:
            if i not in seen and j not in used and hypot(x - dx, y - dy) <= h * 0.14:
                seen.add(i)
                used.add(j)
                group.append((x, y))
        if len(group) > len(best):
            best = group
    # Require strong consensus but allow people to enter or leave the shot.
    if not best:
        return 0.0, 0.0
    shift = tuple(float(v) for v in np.median(best, axis=0))
    if strict or hypot(*shift) >= np.median([row[-1] for row in anchors]):
        small, large = sorted((len(anchors), len(players)))
        minimum = max(5, (3 * small + 3) // 4, (large + 1) // 2)
    if len(best) < minimum:
        return 0.0, 0.0
    return shift


class Tracks:
    """Strong assignments in camera coordinates, followed by weak support."""

    def __init__(self):
        self.counter = 0
        self.reset()

    def reset(self):
        self.last = {}
        self.seen = {}  # ms of consecutive sightings; kept once it reaches 80
        self.widths = {}
        self.grown = {}
        self.features = {}
        self.support = {}
        self.motion = np.eye(3)
        self.runs = defaultdict(list)
        self.fallback = []
        self.previous = None

    def consistent_pan(self, players, ms):
        return _pan(self.last, players, ms, strict=True) != (0.0, 0.0)

    def _rebase(self, matrix, ms):
        a, b, tx = matrix[0]
        c, d, ty = matrix[1]
        scale = hypot(a, c)
        current = {}
        for i, (t, x, y, vx, vy, team, h) in self.last.items():
            dt = ms - t
            if 0 < dt <= 2000 and (dt <= 400 or i in self.features):
                current[i] = (
                    t,
                    a * x + b * y + tx,
                    c * x + d * y + ty,
                    a * vx + b * vy,
                    c * vx + d * vy,
                    team,
                    h * scale,
                )
        self.last = current
        self.motion[:2] = matrix @ self.motion

    def _costs(self, ids, players, ms, features):
        costs = np.full((len(ids), len(players)), np.inf)
        for row, i in enumerate(ids):
            t, x, y, vx, vy, team, height = self.last[i]
            dt = ms - t
            horizon = min(dt, 400)
            for j, p in enumerate(players):
                ratio = p["h"] / height
                if not 0.55 < ratio < 1.8 or (team and not p["team"] and ratio > 1.4):
                    continue
                scale = min(p["h"], height)
                cx = p["x"] + p.get("w", 0) / 2
                distance = hypot(cx - x - vx * horizon, p["y"] - y - vy * horizon)
                radius = scale * (0.55 + dt * 0.0015)
                if distance > radius:
                    continue
                error = 0.0
                conflict = bool(team and p["team"] and p["team"] != team)
                if features[j] is not None and i in self.features:
                    dissimilarity = difference(self.features[i], features[j])
                    error = dissimilarity * (0.5 if dt <= 150 else 1.0)
                    if team and not p["team"]:
                        error += 0.25 * abs(self.support[i]) * dissimilarity
                    if conflict:
                        error += abs(self.support[i]) * (0.3 + 0.7 * dissimilarity)
                elif dt > 400:
                    continue
                elif conflict:
                    error = 1.0
                age = 0 if t == self.previous else 0.12 + dt / 5000
                size = abs(1 - ratio) * 0.55
                cost = distance / radius + size + age + error
                if cost < 1:
                    # Prefer continuing an eligible track when two people share a
                    # single observation. A full assignment still optimizes all pairs.
                    costs[row, j] = cost - int(t == self.previous and not conflict)
        return costs

    def _swallowed(self, track, player, ms):
        """A box that grows both ways at once has probably taken in a neighbour.

        For up to 150 ms it is no evidence of this track's size, motion or shirt.
        Growth in height alone is a player coming out of cover, and growth that
        lasts is accepted.
        """
        width = player.get("w", 0)
        if player["h"] > 1.4 * self.last[track][6] and width > 1.4 * self.widths.get(track, inf):
            return ms - self.grown.setdefault(track, ms) <= 150
        self.grown.pop(track, None)
        self.widths[track] = width or inf
        return False

    def update(self, players, ms, features=None, affine=None):
        if features is None:
            features = [None] * len(players)
        if affine is None:
            dx, dy = _pan(self.last, players, ms)
            if dx or dy:
                self.fallback.append(ms)
            affine = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]])
        self._rebase(affine, ms)
        inverse = np.linalg.inv(self.motion)
        ids = list(self.last)
        costs = self._costs(ids, players, ms, features)
        # A track with no real history must not outbid a proven one for the
        # fuller of two boxes on the same player.
        proven = [self.seen.get(i, 0) >= 80 for i in ids]
        pairs = keep_established(assign(costs), costs, proven, players)
        unmatched = {i for i in range(len(ids))} - {i for i, _ in pairs}
        for k in unmatched:
            self.grown.pop(ids[k], None)  # lasting growth means consecutive sightings
        contested = set()
        for i, j in pairs:
            players[j]["id"] = ids[i]
            if self._swallowed(ids[i], players[j], ms) or any(
                ms - self.last[ids[k]][0] <= 150 and np.isfinite(costs[k, j]) for k in unmatched
            ):
                contested.add(ids[i])
        for p, hist in zip(players, features, strict=True):
            vx = vy = 0.0
            dt = 0
            team = p["team"]
            cx = p["x"] + p.get("w", 0) / 2
            if "id" not in p:
                self.counter += 1
                p["id"] = self.counter
                self.widths[p["id"]] = p.get("w", 0) or inf
            else:
                t, x, y, dx, dy, old, _ = self.last[p["id"]]
                dt = ms - t
                seen = self.seen.get(p["id"], 0)
                if t == self.previous:
                    self.seen[p["id"]] = seen + dt
                elif seen < 80:
                    self.seen[p["id"]] = 0  # only an unbroken streak establishes a track
                alpha = 1 - exp(-dt / 75)
                vx = (1 - alpha) * dx + alpha * (cx - x) / dt
                vy = (1 - alpha) * dy + alpha * (p["y"] - y) / dt
            i = p["id"]
            if team and i not in contested:
                vote = 1 if team == "A" else -1
                weight = exp(-dt / 300)
                self.support[i] = vote + weight * (self.support.get(i, vote) - vote)
            confidence = self.support.get(i, 0)
            team = "A" if confidence > 0 else "B" if confidence < 0 else None
            if i in contested:
                # The measurement stays untouched. A merged centre is an unreliable
                # observation of velocity, scale and shirt for either person.
                t, x, y, dx, dy, old, h = self.last[i]
                pred_x, pred_y = x + dx * (ms - t), y + dy * (ms - t)
                self.last[i] = (ms, (pred_x + cx) / 2, (pred_y + p["y"]) / 2, dx, dy, old, h)
            else:
                self.last[i] = (ms, cx, p["y"], vx, vy, team, p["h"])
            if hist is not None:
                old_hist = self.features.get(i)
                if old_hist is None:
                    self.features[i] = hist
                elif i not in contested and (not team or p["team"] == team):
                    retention = exp(-dt / 200)
                    mix = old_hist * retention + hist * (1 - retention)
                    self.features[i] = mix / np.linalg.norm(mix)
                x, y, _ = inverse @ [cx, p["y"], 1.0]
                h = p["h"] * hypot(inverse[0, 0], inverse[1, 0])
                self.runs[i].append((ms, x, y, h, hist, p))
        self.previous = ms
        return inverse[:2]
