"""Optional RF-DETR Medium person detector, kept apart from ball detection.

Importing this module needs no CV package. Torch and rfdetr load only when the
detector is selected. Medium and its COCO weights are Apache-2.0. The PML 1.0
sizes live in the separate rfdetr[plus] package and are never used.
"""

import sys
from hashlib import file_digest
from pathlib import Path

MEDIUM = "749ff6071828aaffac63e204c4f4135ed3d6cdae4d702e086c360edc3b5768c8"
WEIGHTS = Path(__file__).resolve().parents[1] / "data/local/models/rf-detr-medium.pth"
STRONG, WEAK = 0.28, 0.10
# RF-DETR has no NMS. Above this overlap two boxes cover the same region and
# cannot separate two people. Lower overlaps include real players in contact.
DUPLICATE_IOU = 0.7
# A remembered body may explain a continuing split only this long, matching the
# display bridge. After that both measurements are shown.
SPLIT_BRIDGE_MS = 180


def _iou(a, b):
    width = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    height = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    shared = width * height
    return shared / (a[2] * a[3] + b[2] * b[3] - shared)


def distinct(boxes, kept=()):
    """Drop repeats of a better-scored box. `kept` suppresses but is not returned."""
    out = []
    for box in sorted(boxes, key=lambda b: -b[4]):
        if all(_iou(box, other) < DUPLICATE_IOU for other in (*kept, *out)):
            out.append(box)
    return out


def without_body_crops(players, candidates, samples, previous, history=None, ms=0):
    """Keep one measurement for an isolated player that RF-DETR returned twice.

    `history` receives the boxes to pass as `previous` next frame. After a split
    it holds the earlier body size at the measured feet, never for display.

    For a full box plus the legs, only consider a centred crop with nearly the
    same feet. Nested people in contact can otherwise look similar, even with
    matching kits. Require exactly one overlapping observation in the preceding
    frame of this shot.
    """
    if not previous:
        if history is not None:
            history.extend(players)
        return players, candidates, samples
    boxes = [(p["x"], p["y"], p["w"], p["h"]) for p in players]
    seen = [(p["x"], p["y"], p["w"], p["h"]) for p in previous]
    split = _split_upper_parts(players, boxes, previous, ms)
    drop = set(split)
    for i, (x, y, w, h) in enumerate(boxes):
        team = players[i]["team"]
        if not team:
            continue
        for j, (u, v, width, height) in enumerate(boxes):
            if not (
                abs((y + h) - (v + height)) <= 0.03 * h
                and 0.6 * h <= height <= 0.8 * h
                and x <= u and u + width <= x + w
                and width >= 0.8 * w
                and abs((u + width / 2) - (x + w / 2)) <= 0.05 * w
                and players[j]["team"] == team
            ):
                continue
            if any(_iou(boxes[i], b) for k, b in enumerate(boxes) if k not in (i, j)):
                continue
            overlaps = [value for b in seen if (value := _iou(boxes[i], b))]
            if len(overlaps) == 1 and overlaps[0] >= 0.5:
                drop.add(j)
    if history is not None:
        bodies = dict(split.values())
        for i, p in enumerate(players):
            if i in drop:
                continue
            if i in bodies:
                earlier = previous[bodies[i]]
                w, h = earlier["w"], earlier["h"]
                x, y = round(p["x"] + p["w"] / 2 - w / 2), p["y"] + p["h"] - h
                since = earlier.get("split_since", ms)
                p = dict(p, x=x, y=y, w=w, h=h, split_since=since)
            history.append(p)
    return (
        [p for i, p in enumerate(players) if i not in drop],
        [c for i, c in enumerate(candidates) if i not in drop],
        [s for i, s in enumerate(samples) if i not in drop],
    )


def _split_upper_parts(players, boxes, previous, ms):
    """Map each surplus upper part to (its lower part, the earlier box's index).

    With no full box in this frame, the preceding frame is the only evidence.
    Exactly one box was there, and the pair still spans its head and feet.
    """
    history = [(p["x"], p["y"], p["w"], p["h"]) for p in previous]
    split = {}
    for i, upper in enumerate(boxes):
        team = players[i]["team"]
        if not team:
            continue
        for j, lower in enumerate(boxes):
            if players[j]["team"] != team or lower[1] <= upper[1] or not _iou(upper, lower):
                continue
            # Parts of one body are stacked in one column. Boxes that only
            # touch at their sides are two people.
            shared = min(upper[0] + upper[2], lower[0] + lower[2]) - max(upper[0], lower[0])
            if shared < 0.8 * min(upper[2], lower[2]):
                continue
            near = [k for k, b in enumerate(history) if _iou(upper, b) or _iou(lower, b)]
            if len(near) != 1 or ms - previous[near[0]].get("split_since", ms) > SPLIT_BRIDGE_MS:
                continue
            x, y, w, h = body = history[near[0]]
            left, top = min(upper[0], lower[0]), upper[1]
            right = max(upper[0] + upper[2], lower[0] + lower[2])
            bottom = lower[1] + lower[3]
            union = (left, top, right - left, bottom - top)
            if not (
                max(upper[3], lower[3]) <= 0.8 * h
                and abs(top - y) <= 0.05 * h
                and abs(bottom - (y + h)) <= 0.05 * h
                # A part is narrower than the body and need not be centred on it.
                and all(min(c[0] + c[2], x + w) - max(c[0], x) >= 0.8 * c[2]
                        for c in (upper, lower))
                and _iou(union, body) >= DUPLICATE_IOU
            ):
                continue
            if not any(_iou(union, b) for k, b in enumerate(boxes) if k not in (i, j)):
                # The lower box holds the feet, so the measured pitch point survives.
                split[i] = (j, near[0])
    return split


def people_boxes(rows, width, height, *, weak):
    """Frame-clipped (x, y, w, h, score) boxes. Every other class is ignored."""
    strong, reserve = [], []
    for (left, top, right, bottom), name, score in rows:
        if name != "person" or score < (WEAK if weak else STRONG):
            continue
        x, y = max(0, round(left)), max(0, round(top))
        w, h = min(width, round(right)) - x, min(height, round(bottom)) - y
        if w <= 0 or h <= 0:
            continue
        if score < STRONG:
            reserve.append((x, y, w, h, round(float(score), 5)))
        else:
            strong.append((x, y, w, h, round(float(score), 3)))
    return strong, reserve


def selected(environ):
    """YOLOX unless asked. An unknown name fails instead of silently falling back."""
    name = environ.get("MATCHLENS_PLAYER_DETECTOR") or "yolox"
    if name not in ("yolox", "rfdetr"):
        raise ValueError("Unknown player detector")
    return name


def local_defaults(path, environ):
    """Apply this machine's private detector choice, only if all of it can work.

    An explicit MATCHLENS_PLAYER_DETECTOR always wins. No file means YOLOX.
    RF-DETR needs a named interpreter and existing weights.
    """
    if environ.get("MATCHLENS_PLAYER_DETECTOR") or not path.is_file():
        return
    keys = ("MATCHLENS_PLAYER_DETECTOR", "MATCHLENS_VISION_PYTHON", "MATCHLENS_RFDETR_WEIGHTS")
    chosen = {}
    for line in path.read_text().splitlines():
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip("\"'")
        if key in keys and value:
            chosen[key] = value
    if chosen.get(keys[0]) == "rfdetr":
        python, weights = chosen.get(keys[1]), chosen.get(keys[2]) or WEIGHTS
        if not (python and Path(python).is_file() and Path(weights).is_file()):
            print("data/local/detector.env is incomplete or stale; using YOLOX.", file=sys.stderr)
            return
    environ.update(chosen)


class SplitDetector:
    """People from one detector, balls from another. Neither reads the other's class."""

    def __init__(self, players, balls):
        self.players, self.balls = players, balls

    def detect(self, image, *, reserve=None):
        weak = []
        people, _ = self.players.detect(image, reserve=None if reserve is None else weak)
        people = distinct(people)
        if reserve is not None:
            reserve.extend(distinct(weak, people))
        _, balls = self.balls.detect(image)
        return [people, balls]


def _offline(event, _args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
        raise PermissionError("Local inference only")


class RFDetrPeople:
    """Local Medium COCO weights only, on MPS when available."""

    def __init__(self, weights=WEIGHTS):
        with Path(weights).open("rb") as f:
            if file_digest(f, "sha256").hexdigest() != MEDIUM:
                raise ValueError("Expected the official RF-DETR Medium COCO weights")
        sys.addaudithook(_offline)

        import cv2 as cv
        import torch  # pyright: ignore[reportMissingImports]
        from rfdetr import RFDETRMedium  # pyright: ignore[reportMissingImports]

        self.cv, self.torch = cv, torch
        torch.set_num_threads(4)
        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        model = RFDETRMedium(pretrain_weights=str(Path(weights).resolve()), device=self.device)
        self.predictor = model.inference(
            compile_backend="torchscript", batch_size=1, dtype="float32"
        )

    def detect(self, image, *, reserve=None):
        height, width = image.shape[:2]
        with self.torch.inference_mode():
            found = self.predictor.predict(
                self.cv.cvtColor(image, self.cv.COLOR_BGR2RGB),
                threshold=WEAK - 1e-5,
                include_source_image=False,
            )
        if isinstance(found, list):
            (found,) = found
        rows = zip(found.xyxy.tolist(), found.data["class_name"], found.confidence, strict=True)
        people, weak = people_boxes(rows, width, height, weak=reserve is not None)
        if reserve is not None:
            reserve.extend(weak)
        return [people, []]
