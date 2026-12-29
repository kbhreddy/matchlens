"""Offline ball evidence. YOLOX seeds appearance, never a missing position."""

from itertools import pairwise
from math import hypot

import cv2 as cv
import numpy as np


def _patch(image, box):
    x, y, w, h, _ = box
    pixels = image[y + h // 5 : y + h - h // 5, x + w // 5 : x + w - w // 5].reshape(-1, 3)
    value = pixels.max(axis=1)
    return np.median(pixels[value >= np.median(value)], axis=0)


def _near(a, b, dt, width):
    ra, rb = (p.get("minor", p["radius"]) for p in (a, b))
    scale = max(ra, rb)
    return (
        scale <= 2 * min(ra, rb)
        and hypot(a["x"] - b["x"], a["y"] - b["y"]) <= 2 * scale + width * dt / 1000
    )


def _spots(image, players, colour):
    """Find compact, kit-independent colour components surrounded by turf."""
    hsv = cv.cvtColor(image, cv.COLOR_BGR2HSV)
    hue, saturation, value = map(int, colour)
    if value < 90:
        return []
    pale = saturation < 60
    if pale:
        # Nearby grass tints the edges of a distant white ball.
        mask = cv.inRange(hsv, (0, 0, int(0.65 * value)), (179, 90, 255))
    else:
        low, high = hue - 9, hue + 9
        lower = (max(0, low), int(saturation * 0.55), int(value * 0.65))
        mask = cv.inRange(hsv, lower, (min(high, 179), 255, 255))
        if low < 0 or high >= 180:
            mask |= cv.inRange(
                hsv,
                ((low % 180) if low < 0 else 0, *lower[1:]),
                (179 if low < 0 else high % 180, 255, 255),
            )
    h = float(np.median([p["h"] for p in players]))
    turf_hue = int(np.median(hsv[::16, ::16, 0]))
    grass = cv.inRange(hsv, (max(30, turf_hue - 8), 42, 32), (min(95, turf_hue + 8), 255, 255))
    pitch = cv.integral(grass)
    spots = []
    for x, y, w, d, count in cv.connectedComponentsWithStats(mask)[2][1:].tolist():
        if not (
            0.08 * h <= max(w, d) <= 0.45 * h
            and min(w, d) <= 0.24 * h
            and min(w, d) >= 0.25 * max(w, d)
            and count >= 0.45 * w * d
        ):
            continue
        u, v = x + w // 2, y + d // 2
        if any(
            p["x"] <= u < p["x"] + p["w"] and p["y"] <= v < p["y"] + 0.8 * p["h"] for p in players
        ):
            continue
        diameter = max(w, d)
        # The ball can streak during exposure, unlike a sharp strip of painted line.
        if min(w, d) < 0.55 * diameter and min(w, d) < 0.06 * h:
            continue
        r = 2 * diameter
        surround = hsv[max(0, y - r) : y + d + r, max(0, x - r) : x + w + r]
        # Local turf alone also admits spare balls against advertising boards.
        margin = round(h)
        left, top = max(0, u - margin), max(0, v - margin)
        right, bottom = min(image.shape[1], u + margin), min(image.shape[0], v + margin)
        area = pitch[bottom, right] - pitch[top, right] - pitch[bottom, left] + pitch[top, left]
        if area < 0.63 * 255 * (bottom - top) * (right - left):
            continue
        value = int(hsv[v, u, 2])
        if value - np.median(surround[:, :, 2]) < 40 or (
            not pale and hsv[v, u, 1] < 0.7 * saturation
        ):
            continue
        at_feet = any(
            abs(u - p["x"] - p["w"] / 2) < p["w"] * 0.95
            and abs(v - p["y"] - p["h"]) < 0.22 * p["h"]
            for p in players
        )
        window = mask[
            max(0, y - diameter) : y + d + diameter, max(0, x - diameter) : x + w + diameter
        ]
        nearby = cv.countNonZero(window) - count
        if pale and nearby > 2 * count:
            continue
        local = grass[
            max(0, y - diameter) : y + d + diameter, max(0, x - diameter) : x + w + diameter
        ]
        isolated = nearby < count / 2 and cv.countNonZero(local) >= 0.72 * local.size
        round_spot = min(w, d) >= 0.7 * diameter and count >= (0.65 if at_feet else 0.58) * w * d
        if pale and not isolated and min(w, d) >= 0.65 * diameter:
            continue
        spots.append(
            dict(
                x=u,
                y=v,
                radius=diameter / 2,
                minor=min(w, d) / 2,
                score=round(count / (w * d), 3),
                source="appearance",
                feet=(at_feet or pale) and not (isolated and round_spot and min(w, d) >= 0.10 * h),
                attached=at_feet,
            )
        )
    return spots


class BallTrack:
    def __init__(self):
        self.readings = []

    def observe(self, image, boxes, ms, people=()):
        self.width = image.shape[1]
        candidates = []
        for box in boxes:
            x, y, w, h, score = box
            # A circular logo on a close-up shirt can outscore the real ball.
            if any(
                ph > image.shape[0] * 0.42
                and px <= x + w / 2 <= px + pw
                and py <= y + h / 2 <= py + 0.8 * ph
                for px, py, pw, ph, _ in people
            ):
                continue
            if 0.55 <= w / h <= 1.8 and max(w, h) < 0.25 * min(image.shape[:2]):
                candidates.append(
                    (
                        dict(x=x + w // 2, y=y + h // 2, radius=max(w, h) / 2, score=score),
                        _patch(image, box),
                    )
                )
        self.readings.append((ms, candidates))

    def resolve(self, frames, images):
        seeds = []
        for i, ((ms, previous), (now, current)) in enumerate(pairwise(self.readings), 1):
            frame = frames[i]
            if frame["cut"] or frame["gap"] or not 0 < now - ms <= 100:
                continue
            for p, colour in current:
                if p["score"] >= 0.5 and any(
                    q["score"] >= 0.5
                    and _near(p, q, now - ms, self.width)
                    and np.linalg.norm(colour - c) < 65
                    for q, c in previous
                ):
                    seeds.append(colour)
        if not seeds:
            return
        prototype = np.median(seeds, axis=0)
        colour = cv.cvtColor(np.array([[prototype]], dtype=np.uint8), cv.COLOR_BGR2HSV)[0, 0]
        paths = []
        for frame, image, (ms, rows) in zip(frames, images, self.readings, strict=True):
            if ms != frame["ms"] or image is None:
                raise ValueError("Ball timeline mismatch")
            frame["ball"] = None
            candidates = [p for p, c in rows if np.linalg.norm(c - prototype) < 100]
            if frame["players"] and not any(p["score"] >= 0.5 for p in candidates):
                candidates = _spots(image, frame["players"], colour)
            paths.append(candidates)

        # Confirm paths in both directions. A boot cannot initiate a ball track.
        def support(i, p, step):
            current = p
            clear = 0
            travel = 0
            last = i
            vx = vy = 0
            for k in range(i + step, len(frames) if step > 0 else -1, step):
                edge = frames[max(k, k - step)]
                if edge["cut"] or edge["gap"]:
                    break
                elapsed = abs(frames[k]["ms"] - frames[i]["ms"])
                dt = abs(frames[k]["ms"] - frames[last]["ms"])
                if dt > 100 or elapsed > 400:
                    break
                matches = [q for q in paths[k] if _near(current, q, dt, self.width)]
                if matches:

                    def error(q, x=current["x"] + vx * dt, y=current["y"] + vy * dt):
                        return hypot(q["x"] - x, q["y"] - y)

                    match = min(matches, key=error)
                    if last != i and error(match) > 2 * current["radius"] + self.width * dt / 4000:
                        break
                    vx = (match["x"] - current["x"]) / dt
                    vy = (match["y"] - current["y"]) / dt
                    current = match
                    travel = max(travel, hypot(current["x"] - p["x"], current["y"] - p["y"]))
                    if not current.get("feet"):
                        clear += dt
                    last = k

            return abs(frames[last]["ms"] - frames[i]["ms"]), clear, travel

        unique = []
        for i, candidates in enumerate(paths):
            supported = []
            for p in candidates:
                left, a, dx = support(i, p, -1)
                right, b, dy = support(i, p, 1)
                if p.get("source"):
                    if (
                        dx + dy > self.width * (left + right) / 2500
                        and left + right >= 120
                        and not p["attached"]
                    ):
                        supported.append((a + b + 400, p))
                    elif a + b >= 120 and max(dx, dy) >= p["radius"]:
                        supported.append((a + b, p))
                elif left + right >= 60 and p["score"] >= 0.3:
                    supported.append((left + right, p))
            supported.sort(key=lambda item: item[0], reverse=True)
            winner = supported and (len(supported) == 1 or supported[0][0] > supported[1][0] + 120)
            unique.append(supported[0][1] if winner else None)
        for i, (frame, p) in enumerate(zip(frames, unique, strict=True)):
            if not p:
                continue
            for k in (i - 1, i + 1):
                if 0 <= k < len(frames) and unique[k]:
                    edge = frames[max(k, i)]
                    dt = abs(frames[k]["ms"] - frame["ms"])
                    if (
                        not edge["cut"]
                        and not edge["gap"]
                        and 0 < dt <= 100
                        and _near(p, unique[k], dt, self.width)
                    ):
                        frame["ball"] = {
                            key: v
                            for key, v in p.items()
                            if key not in ("feet", "attached", "minor")
                        }
                        break
