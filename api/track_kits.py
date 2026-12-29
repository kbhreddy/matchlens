"""Offline appearance consensus for stitched observations, separate from raw kit evidence."""

from collections import defaultdict
from itertools import pairwise


def _team(p):
    """Perceptual readings can abstain independently of the online association hint."""
    return p.get("lab_team", p["team"])


def _position(p, players, width, height):
    """Independent spatial evidence for a distinct shirt. No direction or club assumed."""
    feet = p["x"] + p["w"] / 2, p["y"] + p["h"]
    if not (0 < feet[0] < width and 0 < feet[1] < height):
        return None
    sides = [
        [
            (q["x"] + q["w"] / 2, q["y"] + q["h"])
            for q in players
            if q is not p and _team(q) == team and not q.get("color")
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


def _sustained(samples, *, by_team=False):
    """Yield the start of each run supported by 90 confidence-weighted ms."""
    def evidence(p):
        if by_team and _team(p):
            return _team(p)
        return p.get("color") or _team(p)

    support = 0.0
    start = 0
    for i, ((t, a, _), (u, b, _)) in enumerate(pairwise(samples)):
        label = evidence(a)
        if not label or label != evidence(b) or not 0 < u - t <= 150:
            support = 0.0
            start = i + 1
            continue
        previous = support
        support += min(a["score"], b["score"]) * (u - t)
        if previous < 90 <= support:
            yield samples[start][0], label


def split_tracklets(frames):
    """Separate sustained shirt changes before voting. Never create a measurement."""
    next_id = max((p["id"] for f in frames for p in f["players"]), default=0)
    tracks = defaultdict(list)
    shot = 0
    for frame in frames:
        if frame["cut"] or frame["gap"]:
            shot += 1
        for p in frame["players"]:
            tracks[shot, p["id"]].append((frame["ms"], p, None))

    for (_, track), rows in tracks.items():
        strong = [row for row in rows if not row[1].get("recovered")]
        previous = None
        changes = {}
        for ms, label in _sustained(strong, by_team=True):
            if previous and previous != label:
                next_id += 1
                changes[ms] = next_id
            previous = label
        for ms, p, _ in rows:
            track = changes.get(ms, track)
            if track != p["id"]:
                p["association_id"] = p["id"]
                p["id"] = track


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
            if label := p.get("color") or _team(p):
                first.setdefault(label, ms)
                last[label] = ms
                labels[label] += support
                if p.get("color") and _team(p):
                    concurrent[label, _team(p)] += support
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
        compatible = {winner}
        for side in ("A", "B"):
            if concurrent[winner, side] > votes / 2 and votes >= 0.65 * weight:
                competing -= labels.get(side, 0)
                compatible.add(side)
        sustained = last[winner] - first[winner] >= 90
        bracketed = min(halves[winner, True], halves[winner, False]) >= 90
        if (
            sustained
            and votes >= max(90, 0.85 * competing)
            and all(label in compatible for _, label in _sustained(samples))
            and (votes >= 0.5 * weight or bracketed)
        ):
            if winner in ("A", "B"):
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
