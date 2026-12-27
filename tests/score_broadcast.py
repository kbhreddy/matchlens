"""Score private, manually labelled preview pixels after inference. No network access."""

import json
import sys
from math import dist
from pathlib import Path


def score(analysis, labels):
    """Greedy one-to-one matching of player and ball centres at exact source ticks."""
    if analysis["state"] != "ready" or not labels["frames"]:
        raise ValueError("Supply ready observations and at least one labelled frame")
    if any(analysis[k] != labels[k] for k in ("width", "height", "time_base")):
        raise ValueError("Preview size or source time base differs")
    frames = {frame["pts"]: frame for frame in analysis["frames"]}
    if len(frames) != len(analysis["frames"]):
        raise ValueError("Repeated observation timestamp")
    result = {k: dict(matched=0, predicted=0, labelled=0) for k in ("players", "ball")}
    for label in labels["frames"]:
        frame = frames.pop(label["pts"], None)
        if frame is None:
            raise ValueError("Repeated or unmatched label timestamp")
        for kind, tolerance in (("players", 16), ("ball", 6)):
            if kind == "players":
                truth = label[kind]
                points = [(p["x"] + p["w"] / 2, p["y"] + p["h"] / 2) for p in frame[kind]]
            else:
                truth = [] if label[kind] is None else [label[kind]]
                ball = frame[kind]
                points = [] if ball is None else [(ball["x"], ball["y"])]
            if any(not (0 <= x < labels["width"] and 0 <= y < labels["height"]) for x, y in truth):
                raise ValueError("Label outside the preview")
            pairs = sorted((dist(a, b), i, j) for i, a in enumerate(truth)
                           for j, b in enumerate(points))
            used, matched = set(), set()
            for distance, i, j in pairs:
                if distance > tolerance:
                    break
                if i not in matched and j not in used:
                    matched.add(i)
                    used.add(j)
            result[kind]["matched"] += len(matched)
            result[kind]["labelled"] += len(truth)
            result[kind]["predicted"] += len(points)
    return result


if __name__ == "__main__":
    print(json.dumps(score(*(json.loads(Path(p).read_text()) for p in sys.argv[1:])), indent=2))
