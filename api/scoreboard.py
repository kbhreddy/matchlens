"""Conservative local reader for pairs of three-letter, light-on-colour score tiles."""

from functools import lru_cache
from pathlib import Path
from string import ascii_uppercase

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _normal(mask):
    x, y, w, h = cv.boundingRect(mask)
    return cv.resize(mask[y : y + h, x : x + w], (18, 22), interpolation=cv.INTER_AREA) > 110


@lru_cache(maxsize=1)
def _letters():
    patterns = []
    font = ImageFont.load_default(size=34)
    for letter in ascii_uppercase:
        shapes = []
        for stroke in (0, 1, 2):
            glyph = Image.new("L", (64, 64))
            ImageDraw.Draw(glyph).text((4, 4), letter, font=font, fill=255, stroke_width=stroke)
            shapes.append(_normal(np.asarray(glyph)))
        for weight in (3, 5, 7):
            mask = np.zeros((48, 48), np.uint8)
            cv.putText(mask, letter, (6, 36), cv.FONT_HERSHEY_SIMPLEX, 1.3, 255, weight)
            shapes.append(_normal(mask))
        # Geometric sans-serif M and W often have a much shallower central
        # vertex than the otherwise similar Hershey / Pillow glyphs.
        for depth in (17, 23):
            if letter in "MW":
                mask = np.zeros((48, 48), np.uint8)
                path = np.array([(6, 40), (6, 6), (22, depth), (38, 6), (38, 40)], dtype=np.int32)
                cv.polylines(mask, [path], False, 255, 8)
                shapes.append(_normal(mask if letter == "M" else cv.flip(mask, 0)))
            else:
                shapes.append(shapes[0])
        patterns.append(shapes)
    return np.array(patterns)


def _read(mask, group):
    name = ""
    for x, y, w, h in group:
        char = _normal(mask[y : y + h, x : x + w])
        errors = np.mean(_letters() != char, axis=(2, 3)).min(axis=1)
        if errors.min() > 0.24:
            return None
        name += ascii_uppercase[int(errors.argmin())]
    return name


def tiles(image):
    """Require aligned, similarly sized glyphs and a coloured backing on both sides."""
    for threshold in (190, 170, 210):
        mask = cv.inRange(image, (threshold,) * 3, (255,) * 3)
        boxes = sorted(
            (int(x), int(y), int(w), int(h))
            for x, y, w, h, area in cv.connectedComponentsWithStats(mask)[2][1:]
            if 8 <= h <= 50 and 0.13 * h <= w <= 1.5 * h and area > 0.20 * w * h
        )
        if len(boxes) > 120:
            continue
        candidates = []
        for i, (x, y, w, h) in enumerate(boxes):
            group = [(x, y, w, h)]
            for other in boxes[i + 1 :]:
                a, b, c, d = other
                gap = a - group[-1][0] - group[-1][2]
                if gap > h * 0.55:
                    break
                if gap >= -1 and abs(y - b) <= h * 0.2 and abs(h - d) <= h * 0.25:
                    group.append(other)
                    if len(group) == 3:
                        break
            if len(group) != 3:
                continue
            end = group[-1][0] + group[-1][2]
            # Do not accept three letters embedded in a longer caption.
            if any(
                abs(b - y) <= h * 0.2
                and abs(h - d) <= h * 0.25
                and (-1 <= x - a - c <= h * 0.55 or -1 <= a - end <= h * 0.55)
                for a, b, c, d in boxes
                if (a, b, c, d) not in group
            ):
                continue
            patch = image[y : y + h, x:end]
            bg = patch[mask[y : y + h, x:end] == 0]
            if not len(bg):
                continue
            colour = np.median(bg, axis=0)
            if np.ptp(colour) < 30 or np.median(np.linalg.norm(bg - colour, axis=1)) > 55:
                continue
            code = _read(mask, group)
            if code:
                candidates.append((x, y, h, code, "#" + bytes(colour[::-1].astype("uint8")).hex()))
        for i, (x, y, h, code, color) in enumerate(candidates):
            for a, b, d, name, other_color in candidates[i + 1 :]:
                if (
                    4 * h <= a - x <= 17 * h
                    and abs(b - y) <= h * 0.25
                    and abs(d - h) <= h * 0.25
                    and name != code
                ):
                    return {code: color, name: other_color}
    return None


def read_scoreboard(path: Path):
    """Suppress moving background with a median of the opening and later frames."""
    video = cv.VideoCapture(str(path), cv.CAP_FFMPEG)
    try:
        count = int(video.get(cv.CAP_PROP_FRAME_COUNT))
        if count < 5:
            return None
        samples = []
        for index in np.linspace(0, count - 1, 5, dtype=int):
            if index:
                video.set(cv.CAP_PROP_POS_FRAMES, int(index))
            ok, image = video.read()
            if ok:
                samples.append(image[: image.shape[0] // 5].copy())
        if len(samples) < 3:
            return None
        return tiles(np.median(samples, axis=0).astype(np.uint8))
    except (cv.error, ValueError, OverflowError):
        # Missing optional scoreboard evidence must never fail a valid preview.
        return None
    finally:
        video.release()
