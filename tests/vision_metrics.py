"""Score a generated minute after inference. Never use these labels to process uploads."""

import json
import sys
from math import dist
from pathlib import Path

from api.demo_video import RATE, labels


def score(frames):
    if [row["ms"] for row in frames] != [i * 1000 // RATE for i in range(60 * RATE)]:
        raise ValueError("Expected the complete synthetic demo")
    seen = {}
    prolonged = retained = 0
    switches = reacquired = changed = found = balls = correct_balls = predictions = 0
    for n, frame in enumerate(frames):
        feet, centre = labels(n / RATE)
        players = frame["players"]
        points = [(p["x"] + p["w"] / 2, p["y"] + p["h"] - 1) for p in players]
        predictions += len(players)
        pairs = sorted((dist(a, b), i, j) for i, a in enumerate(feet) for j, b in enumerate(points))
        used, matched = set(), set()
        for distance, i, j in pairs:
            if distance > 8 or i in matched or j in used:
                continue
            matched.add(i)
            used.add(j)
            found += 1
            track = players[j]["id"]
            if i in seen:
                previous, last = seen[i]
                switches += track != previous
                if n - last > 1:
                    reacquired += 1
                    changed += track != previous
                    # Measure from the first missing sample, beyond the 400 ms memory horizon.
                    if frame["ms"] - frames[last + 1]["ms"] > 400:
                        prolonged += 1
                        retained += track == previous
            seen[i] = track, n
        if ball := frame["ball"]:
            balls += 1
            correct_balls += dist((ball["x"], ball["y"]), centre) <= 5
    return {
        "player_matches": found,
        "player_detections": predictions,
        "player_labels": len(frames) * 22,
        "ball_matches": correct_balls,
        "ball_detections": balls,
        "ball_labels": len(frames),
        "switches": switches,
        "reacquired": reacquired,
        "switched_after_absence": changed,
        "prolonged_returns": prolonged,
        "same_id_after_prolonged": retained,
        "calibrated": sum(f["calibrated"] for f in frames),
        "cuts": sum(f["cut"] for f in frames),
    }


if __name__ == "__main__":
    print(json.dumps(score(json.loads(Path(sys.argv[1]).read_text())["frames"]), indent=2))
