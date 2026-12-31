"""One-to-one assignments and offline links between disjoint runs in one shot."""

from bisect import bisect_right
from collections import defaultdict
from itertools import pairwise
from math import hypot

import cv2 as cv
import numpy as np
from scipy.optimize import linear_sum_assignment


def assign(costs):
    """A dummy column per row makes leaving a track unmatched a valid choice."""
    rows, cols = costs.shape
    if not rows or not cols:
        return []
    augmented = np.hstack((costs, np.ones((rows, rows))))
    left, right = linear_sum_assignment(augmented)
    return [
        (int(i), int(j)) for i, j in zip(left, right, strict=True) if j < cols and costs[i, j] < 1
    ]


def _is_crop(crop, full):
    """The detector saw part of one player again: head and body, or body and legs.

    A crop lies almost wholly inside the full box, is clearly shorter and shares
    its top or bottom. A box of the same height that is only wider or narrower
    has more likely taken in a neighbour, and different kits are two people.
    """
    if crop.get("team") and full.get("team") and crop["team"] != full["team"]:
        return False
    slack = 0.03 * full["h"]
    bottom = crop["y"] + crop["h"] - full["y"] - full["h"]
    if crop["h"] > 0.8 * full["h"] or min(abs(crop["y"] - full["y"]), abs(bottom)) > slack:
        return False
    across = min(crop["x"] + crop.get("w", 0), full["x"] + full.get("w", 0)) - max(
        crop["x"], full["x"]
    )
    down = min(crop["y"] + crop["h"], full["y"] + full["h"]) - max(crop["y"], full["y"])
    area = crop.get("w", 0) * crop["h"]
    return across > 0 and down > 0 and across * down >= 0.8 * area


def keep_established(pairs, costs, proven, boxes):
    """Keep a proven track on the full box when the alternative is a crop of it.

    The joint optimum can push it onto the crop so that a track with no history,
    often one born or revived on that duplicate, gets the full box and later the
    player. No box is dropped, and two proven tracks are never reordered.
    """
    chosen = dict(pairs)
    for old in [row for row in chosen if proven[row]]:
        for new, box in list(chosen.items()):
            mine = chosen[old]
            # Never take a box from a track that fits it better, such as one that
            # followed its player more recently than a stale track did.
            if (proven[new] or costs[old, box] >= costs[old, mine]
                    or costs[new, box] < costs[old, box]
                    or not _is_crop(boxes[mine], boxes[box])):
                continue
            chosen[old] = box
            if costs[new, mine] < 1:
                chosen[new] = mine
            else:
                del chosen[new]
    return list(chosen.items())


def torso(image, p):
    """Unit-length square-root histogram, with a separate achromatic channel."""
    x, y, w, h = (round(p[k]) for k in ("x", "y", "w", "h"))
    left, right = max(0, x + w // 5), min(image.shape[1], x + w - w // 5)
    top, bottom = max(0, y + h // 5), min(image.shape[0], y + h // 2)
    if left >= right or top >= bottom:
        return None
    patch = image[top:bottom, left:right]
    if not patch.size:
        return None
    hue, sat, val = cv.split(cv.cvtColor(patch, cv.COLOR_BGR2HSV))
    bins = np.where(sat < 48, 12 + val // 64, hue // 15)
    hist = np.bincount(bins.ravel(), minlength=16)
    return np.sqrt(hist / bins.size)


def difference(left, right):
    return max(0.0, 1.0 - float(left @ right))


def _endpoint(run, reverse):
    edge = run[-1] if reverse else run[0]
    window = [p for p in run if abs(p[0] - edge[0]) <= 250]
    # Use the whole endpoint window so a single merged box cannot set its scale.
    times = np.array([p[0] - edge[0] for p in window])
    positions = np.array([p[1:3] for p in window])
    h = np.median([p[3] for p in window])
    slopes = [
        (positions[j] - positions[i]) / (times[j] - times[i])
        for i in range(len(times))
        for j in range(i + 1, len(times))
        if times[j] - times[i] >= 0.5 * (times[-1] - times[0])
    ]
    velocity = np.median(slopes, axis=0) if slopes else np.zeros(2)
    x, y = np.median(positions - times[:, None] * velocity, axis=0)
    hist = np.mean([p[4] for p in window], axis=0)
    return (edge[0], x, y, h), *velocity, hist / np.linalg.norm(hist)


def _team(run):
    votes = defaultdict(float)
    for left, right in pairwise(run):
        dt = right[0] - left[0]
        if 0 < dt <= 150:
            for p in (left[-1], right[-1]):
                if p.get("team"):
                    votes[p["team"]] += p["score"] * dt / 2
    if votes:
        winner = max(votes, key=votes.__getitem__)
        if votes[winner] >= 0.75 * sum(votes.values()) and votes[winner] >= 60:
            return winner
    return None


def stitch(runs, fallback=()):
    """Only join mutual, unambiguous endpoints. Return boundaries unsafe for recovery."""
    ids = sorted(
        (i for i, run in runs.items() if run[-1][0] - run[0][0] >= 80),
        key=lambda i: runs[i][0][0],
    )
    times = [runs[i][0][0] for i in ids]
    starts = [_endpoint(runs[i], False) for i in ids]
    teams = {i: _team(runs[i]) for i in ids}
    outgoing, incoming = defaultdict(list), defaultdict(list)
    for track in ids:
        (t, x, y, h), vx, vy, hist = _endpoint(runs[track], True)
        for j in range(bisect_right(times, t), bisect_right(times, t + 2000)):
            child = ids[j]
            if teams[track] and teams[child] and teams[track] != teams[child]:
                continue
            (u, a, b, k), dx, dy, other = starts[j]
            # Player-derived displacement cannot corroborate a second association.
            if bisect_right(fallback, t - 250) != bisect_right(fallback, u + 250):
                continue
            if not 0.7 < h / k < 1.43:
                continue
            dt = u - t
            horizon = min(dt, 500)
            forward = hypot(a - x - vx * horizon, b - y - vy * horizon)
            backward = hypot(a - x - dx * horizon, b - y - dy * horizon)
            scale = min(h, k)
            spatial = (forward + backward) / (2 * scale * (0.55 + dt / 1000))
            cost = spatial + 2 * difference(hist, other) + abs(h - k) / scale + dt / 5000
            if cost < 1.15:
                outgoing[track].append((cost, child))
                incoming[child].append((cost, track))

    def unique(options):
        score, target = min(options)
        if score < 1 and sum(cost < score + 0.15 for cost, _ in options) == 1:
            return target
        return None

    roots, boundaries = {}, set()
    for track in ids:
        if not outgoing[track]:
            continue
        child = unique(outgoing[track])
        if child is None or unique(incoming[child]) != track:
            continue
        root = roots[child] = roots.get(track, track)
        boundaries.add((runs[child][0][0], root))
        for *_, p in runs[child]:
            p["id"] = root
    return boundaries
