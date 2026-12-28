"""Pixel-only observations. Network confidence and visual fit are not accuracy measures."""

from functools import lru_cache
from hashlib import file_digest
from math import hypot
from pathlib import Path

import cv2 as cv
import numpy as np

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

    def detect(self, bgr):
        height, width = bgr.shape[:2]
        scale = 640 / max(width, height)
        resized = cv.resize(bgr, (max(1, int(width * scale)), max(1, int(height * scale))))
        padded = np.full((640, 640, 3), 114, np.uint8)
        padded[: resized.shape[0], : resized.shape[1]] = resized
        self.net.setInput(cv.dnn.blobFromImage(padded, swapRB=True))
        raw = self.net.forward()[0]
        scores = raw[:, 4:5] * raw[:, [5, 37]]
        out = []
        for k, threshold in enumerate((0.28, 0.18)):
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
                    group.append((x1, y1, x2 - x1, y2 - y1, round(conf[i], 3)))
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

    def learn(self, colours):
        if self.centres is not None or len(colours) < 6:
            return
        samples = np.array(colours, dtype=float)
        distance = np.linalg.norm(samples[:, None] - samples, axis=2)
        neighbours = distance < 55
        modes = []
        for i in np.argsort(-neighbours.sum(axis=1)):
            if neighbours[i].sum() < 3:
                break
            centre = np.median(samples[neighbours[i]], axis=0)
            if not modes or np.linalg.norm(centre - modes[0]) > 98:
                modes.append(centre)
            if len(modes) == 2:
                # BGR red minus blue orders cool to warm. Break ties by colour.
                self.centres = np.array(sorted(modes, key=lambda c: (c[2] - c[0], *c)))
                break

    def classify(self, colours, reliable=None):
        if reliable is None:
            reliable = [True] * len(colours)
        self.learn([c for c, ok in zip(colours, reliable, strict=True) if ok])
        if self.centres is None:
            return [None] * len(colours)
        if not colours:
            return []
        samples = np.array([c if c is not None else [0, 0, 0] for c in colours], dtype=float)
        delta = samples[:, None] - self.centres
        # Downweight illumination changes for coloured kits. For black and
        # white kits, brightness itself is important evidence.
        coloured = np.ptp(self.centres, axis=1) > 35
        delta[:, coloured] -= 0.5 * delta[:, coloured].mean(axis=2, keepdims=True)
        distances = np.linalg.norm(delta, axis=2)
        hues = self.centres - self.centres.mean(axis=1, keepdims=True)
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


class Tracks:
    """One-to-one association with short velocity memory. Never emit a prediction."""

    def __init__(self):
        self.last = {}
        self.counter = 0

    def update(self, players, ms):
        self.last = {i: row for i, row in self.last.items() if ms - row[0] <= 400}
        choices = []
        for j, p in enumerate(players):
            for i, (t, x, y, vx, vy, team, height) in self.last.items():
                if (team and p["team"] and p["team"] != team) or not 0.5 < p["h"] / height < 2:
                    continue
                dt = ms - t
                d = hypot(p["x"] - x - vx * dt, p["y"] - y - vy * dt)
                radius = max(6, height * (0.36 + 0.002 * dt))
                if d <= radius:
                    choices.append((d / radius, j, i))
        used = set()
        for _, j, i in sorted(choices):
            if i not in used and "id" not in players[j]:
                players[j]["id"] = i
                used.add(i)
        for p in players:
            vx = vy = 0.0
            team = p["team"]
            if "id" not in p:
                self.counter += 1
                p["id"] = self.counter
            else:
                t, x, y, dx, dy, old, _ = self.last[p["id"]]
                vx = 0.6 * dx + 0.4 * (p["x"] - x) / (ms - t)
                vy = 0.6 * dy + 0.4 * (p["y"] - y) / (ms - t)
                team = team or old
            self.last[p["id"]] = (ms, p["x"], p["y"], vx, vy, team, p["h"])
