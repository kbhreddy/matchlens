"""Offline appearance consensus for stitched observations, separate from raw kit evidence."""

from collections import defaultdict
from itertools import pairwise


def _position(p, players, width, height):
    """Independent spatial evidence for a distinct shirt. No direction or club assumed."""
    feet = p["x"] + p["w"] / 2, p["y"] + p["h"]
    if not (0 < feet[0] < width and 0 < feet[1] < height):
        return None
    sides = [
        [
            (q["x"] + q["w"] / 2, q["y"] + q["h"])
            for q in players
            if q is not p and q["team"] == team and not q.get("color")
        ]
        for team in ("A", "B")
    ]
    if min(map(len, sides)) < 3:
        return None
    if p.get("pitch") is not None:
        x, y = p["pitch"]
        # PitchMapper projects to the nominal 105 x 68 metre pitch.
        if min(x, 105 - x) <= 5.5 and abs(y - 34) <= 9.16:
            return "goalkeeper"
        if min(x, 105 - x) <= 16.5:
            return None
    if all(
        min(axis) < coordinate < max(axis)
        for side in sides
        for coordinate, axis in zip(feet, zip(*side, strict=True), strict=True)
    ):
        return "official"
    return None


def _conflicting_run(samples, winner):
    """A long track may contain two players even when one dominates the vote."""
    support = 0.0
    for (start, a, _), (end, b, _) in pairwise(samples):
        dt = end - start
        if not 0 < dt <= 150 or not a["team"] or a["team"] == winner or b["team"] != a["team"]:
            support = 0.0
            continue
        support += min(a["score"], b["score"]) * dt
        if support >= 90:
            return True
    return False


def _vote(samples):
    labels: dict[str, float] = defaultdict(float)
    midpoint = (samples[0][0] + samples[-1][0]) / 2
    halves: dict[tuple[str, bool], float] = defaultdict(float)
    positions: dict[tuple[str, str], float] = defaultdict(float)
    concurrent: dict[tuple[str, str], float] = defaultdict(float)
    first, last = {}, {}
    weight = 0.0
    # Integrate the observed intervals. A long absence cannot amplify a single reading.
    for a, b in pairwise(samples):
        elapsed = b[0] - a[0]
        if not 0 < elapsed <= 150:
            continue
        for ms, p, position in (a, b):
            support = p["score"] * elapsed / 2
            weight += support
            if label := p.get("color") or p["team"]:
                first.setdefault(label, ms)
                last[label] = ms
                labels[label] += support
                if p.get("color") and p["team"]:
                    concurrent[label, p["team"]] += support
                halves[label, ms <= midpoint] += support
                if position:
                    positions[label, position] += support
    team = color = None
    role = "unknown"
    if labels:
        winner = max(labels, key=labels.__getitem__)
        votes = labels[winner]
        # A measured swatch sometimes also triggers the nearest team classifier.
        # Discount only the label repeatedly observed on that very same shirt.
        competing = sum(labels.values())
        for side in ("A", "B"):
            if concurrent[winner, side] > votes / 2 and votes >= 0.65 * weight:
                competing -= labels.get(side, 0)
        sustained = last[winner] - first[winner] >= 90
        bracketed = min(halves[winner, True], halves[winner, False]) >= 90
        if (
            sustained
            and votes >= max(90, 0.85 * competing)
            and (votes >= 0.5 * weight or bracketed)
        ):
            if winner in ("A", "B"):
                if not _conflicting_run(samples, winner):
                    team, role = winner, "player"
            else:
                color = winner
                for candidate in ("goalkeeper", "official"):
                    if positions[winner, candidate] >= max(500, 0.8 * weight):
                        role = candidate
    for _, p, _ in samples:
        p["consensus"] = dict(team=team, color=color, role=role)


def vote_kits(frames, width, height):
    """Annotate strong measurements only. Never alter an ID, geometry or raw reading."""
    tracks = defaultdict(list)
    for frame in frames:
        if frame["cut"] or frame["gap"]:
            for samples in tracks.values():
                _vote(samples)
            tracks.clear()
        players = [p for p in frame["players"] if not p.get("recovered")]
        for p in players:
            position = _position(p, players, width, height) if p.get("color") else None
            tracks[p["id"]].append((frame["ms"], p, position))
    for samples in tracks.values():
        _vote(samples)
