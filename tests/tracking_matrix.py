"""Strict synthetic association gate. Run PYTHONPATH=. .venv/bin/python tests/tracking_matrix.py

Scripted measurements isolate tracking from detector recall. Real Scene processing
samples generated BGR pixels. No weights, files, role labels or IDs enter Scene.
Exit 1 on any failed case, including known failures on the 6B.3 baseline.
"""

import json
from dataclasses import dataclass
from unittest.mock import Mock


@dataclass(frozen=True)
class Case:
    name: str
    width: int = 640
    fps: int = 20
    speed: int = 0  # Signed horizontal player speed at the reference resolution, px/s.


VARIATIONS = (
    Case("control"),
    Case("crossing", speed=100),
    Case("low_resolution", 320, 15, speed=100),
    Case("high_resolution", 1280, 30, speed=100),
    Case("hd25", 1280, 25, speed=100),
    Case("fullhd50", 1920, 50, speed=100),
    Case("uhd60", 3840, 60, speed=100),
    Case("pan_zoom"),
    Case("similar_kits", speed=100),
    Case("low_contrast", speed=100),
    Case("hard_cut"),
)
OCCLUSIONS = (Case("disappearance"), Case("slow_crossing", speed=-40))
CASES = VARIATIONS + OCCLUSIONS


def sample(case, ms):
    """Six formation anchors, a player and an official on a 640 x 360 reference grid."""
    scale = case.width / 640
    pan = 0
    zoom = 1
    if case.name == "pan_zoom":
        progress = min(1, max(0, (ms - 400) / 200))
        pan = 120 * (progress - 0.5)
        zoom = 1 + 0.12 * progress
    cut = case.name == "hard_cut" and ms >= 600
    grass = (90, 205, 100) if cut else (30, 120, 40)
    blue = (205, 95, 60)
    red = (195, 115, 80) if case.name == "similar_kits" else (50, 65, 210)
    yellow = (30, 210, 225)
    patches = {}

    def add(name, x, y, colour):
        if cut:
            x = 640 - x
        left = round(scale * (320 + pan + (x - 330) * zoom))
        top = round(scale * (180 + (y - 180) * zoom))
        w, h = round(20 * zoom * scale), round(44 * zoom * scale)
        patches[name] = (left, top, w, h), colour

    for i, x in enumerate((150, 320, 490)):
        add(f"blue{i}", x, 60, blue)
        add(f"red{i}", x, 260, red)
    offset = (ms - 600) * case.speed / 1000 if case.speed else -60
    if not (case.name == "disappearance" and 300 <= ms < 800):
        add("player", 320 + offset, 160, blue)
    add("official", 320 - offset, 160, yellow)
    boxes = {name: rect for name, (rect, _) in patches.items()}
    # While the two bodies overlap, the detector reports only their union.
    # Neither person is uniquely identifiable in that measurement.
    if abs(offset) < 10:
        x, y, w, h = boxes.pop("player")
        other = boxes.pop("official")[0]
        boxes["merged"] = (min(x, other), y, w + abs(x - other), h)
    return grass, patches, boxes


def ticks(case):
    for pts in range(round(1.2 * case.fps) + 1):
        yield pts, round(pts * 1000 / case.fps)


def observations(case, *, offline=False):
    import numpy as np

    from api.track_kits import split_tracklets, vote_kits
    from api.vision_worker import Scene

    detector = Mock()
    scene = Scene(detector)
    frames = []
    for pts, ms in ticks(case):
        grass, patches, boxes = sample(case, ms)
        image = np.full((case.width * 9 // 16, case.width, 3), grass, np.uint8)
        for (x, y, w, h), colour in patches.values():
            image[y : y + h, x : x + w] = colour
        if case.name == "low_contrast":
            # Gradual shadow with reduced separation between the shirt and turf.
            image = (image * (0.75 - 0.35 * ms / 1200) + 26).astype(np.uint8)

        # Sort by location so input order cannot carry identity through the crossing.
        detector.detect.return_value = [(*box, 0.9) for box in sorted(boxes.values())], []
        frame = scene.frame(image, ms, pts, False)
        if offline:
            frames.append(frame)
        else:
            yield frame
    if offline:
        scene.finish_shot()
        split_tracklets(frames)
        vote_kits(frames, image.shape[1], image.shape[0])
        yield from frames


def evaluate(case, frames):
    failures = []
    previous = {}
    retired = set()
    count = 0
    for (pts, ms), frame in zip(ticks(case), frames, strict=True):
        count += 1
        _, _, boxes = sample(case, ms)
        cut = case.name == "hard_cut" and ms == 600
        if (frame["ms"], frame["pts"], frame["gap"], frame["cut"]) != (ms, pts, False, cut):
            failures.append(f"{ms}ms unexpected clock, gap or cut")
        if cut:
            retired.update(previous.values())
            previous.clear()
        players = frame["players"]
        ids = {p.get("id") for p in players}
        if len(ids) != len(players) or None in ids or ids & retired:
            failures.append(f"{ms}ms duplicate, missing or cross-cut ID")
        labels = {box: name for name, box in boxes.items()}
        actual = [(p["x"], p["y"], p["w"], p["h"]) for p in players]
        if sorted(actual) != sorted(boxes.values()):
            failures.append(f"{ms}ms measured boxes changed")
            continue
        for rect, player in zip(actual, players, strict=True):
            name = labels[rect]
            if name == "merged":
                continue
            track = player.get("id")
            if name in previous and previous[name] != track:
                failures.append(f"{ms}ms {name} ID {previous[name]} -> {track}")
            previous[name] = track
            # Unknown remains valid. A positive assignment needs support.
            expected = "B" if name.startswith("red") else "A"
            if name == "official" or case.name == "similar_kits":
                expected = None
            if player.get("lab_team") not in (None, expected):
                failures.append(f"{ms}ms {name} unsupported Lab assignment")
            if player.get("consensus", {}).get("team") not in (None, expected):
                failures.append(f"{ms}ms {name} voted an unsupported team")
            if player["team"] not in (None, expected):
                failures.append(f"{ms}ms {name} assigned an unsupported team")
    return dict(case=case.name, width=case.width, fps=case.fps, frames=count, failures=failures)


if __name__ == "__main__":
    results = [evaluate(case, observations(case)) for case in CASES]
    failed = sum(bool(row["failures"]) for row in results)
    print(json.dumps(dict(synthetic=True, detector="scripted", failed=failed, results=results)))
    raise SystemExit(int(failed > 0))
