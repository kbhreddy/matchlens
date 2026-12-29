"""Compare two complete tracking timelines including default-view IDs.

Example: python tests/tracking_gate.py --baseline before.json after.json
         --historical-short 456 --min-reduction 0.95

Exit 0 for improvement meeting all thresholds, 1 for failure, 2 for invalid inputs.
Interruptions count returns, so continuity alone cannot prove identity accuracy.
"""

import argparse
import json
import sys
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from typing import NotRequired, TypedDict

BASELINE_SHA256 = "2feeedbf85ce274ab0e3d107349c7806a3c28d94244dfc821a7333d0b3a4851d"
BASELINE_6B5 = "939fdd1aaef861db562e849af383dc5f34e4a48832fcd1935db371beed38a538"
HISTORICAL_SHORT = 456
MIN_REDUCTION = 0.95
# b1e6583 ledgers, each judged against its own clip's history. The unverified
# 32 s clip has no older count, so its pinned baseline count is the reference.
BASELINE_6B6 = {
    "eae9d57e9d3375f545c641705e41a6cf2c31cdaba6a06b24d4ca6b7868c4ed0c": HISTORICAL_SHORT,
    "e4b81e138111046c89b071087056c5e9dd24d93b7e81199683ce16cc97891b3b": 23,
}


class Metrics(TypedDict):
    frames: int
    original: dict[str, int]
    raw: dict[str, int]
    visible: dict[str, int]
    recovered: int
    filtered: int
    estimates: int
    measured_visible: int
    newly_hidden: NotRequired[int]
    joins: NotRequired[int]
    splits: NotRequired[int]


class RecoveryMismatch(ValueError):
    """Report both complete ledgers, comparing IDs only on common measurements."""

    def __init__(self, metrics: Metrics, added: int, removed: int):
        super().__init__("Recovered measurements changed")
        self.metrics = metrics
        self.delta = dict(added=added, removed=removed)


def _ids(values):
    if (
        not isinstance(values, list)
        or any(type(i) is not int or i <= 0 for i in values)
        or len(set(values)) != len(values)
    ):
        raise ValueError("Expected unique positive integer IDs in each frame")
    return set(values)


def _boxes(players):
    by_observation = {}
    for p in players:
        key = (
            p["x"],
            p["y"],
            p["w"],
            p["h"],
            p["score"],
            tuple(p["pitch"]) if p["pitch"] is not None else None,
            p["shirt"],
            p.get("recovered", False),
        )
        if key in by_observation:
            raise ValueError("Duplicate observation makes identity comparison ambiguous")
        by_observation[key] = p["id"]
    return by_observation


def _continuity(frames, samples):
    # Last occupied index gives the first missing timestamp even at variable frame rates.
    last = {}
    tracks = gaps = short = one_missing = opening = flashes = 0
    for i, ids in enumerate(samples):
        if frames[i]["cut"] or frames[i]["gap"] or not frames[i]["players"]:
            last.clear()
        for track in ids:
            prev, was_start = last.get(track, (None, False))
            if prev is None:
                tracks += 1
            elif i > prev + 1:
                missing = frames[prev + 1]["ms"]
                gaps += 1
                short += frames[i]["ms"] - missing <= 100
                one_missing += i == prev + 2
                opening += missing - frames[0]["ms"] < 8000
            # Count a one-sample run on arrival and cancel it on its second sample.
            start = prev is None or i != prev + 1
            if start:
                flashes += 1
            elif was_start:
                flashes -= 1
            last[track] = (i, start)
    return dict(
        count=sum(map(len, samples)),
        tracks=tracks,
        gaps=gaps,
        short=short,
        one_missing=one_missing,
        opening=opening,
        flashes=flashes,
    )


def evaluate(frames, baseline=None) -> Metrics:
    if not isinstance(frames, list) or not frames:
        raise ValueError("Expected a nonempty frame list")
    if baseline is not None and len(frames) != len(baseline):
        raise ValueError("Frame counts differ")

    original, raw, visible = [], [], []
    recovered = estimates = newly_hidden = added = removed = 0
    last_ms, pending = {}, set()
    old_to_new, new_to_old = defaultdict(set), defaultdict(set)
    for i, row in enumerate(frames):
        for key in ("ms", "pts"):
            if type(row[key]) is not int or (i and row[key] <= frames[i - 1][key]):
                raise ValueError(f"Invalid or unordered {key} at frame {i}")
        if type(row["cut"]) is not bool or type(row["gap"]) is not bool:
            raise ValueError("Expected boolean cut and gap flags")
        players = row["players"]
        if not isinstance(players, list):
            raise ValueError("Expected a player list")
        for p in players:
            if (
                type(p.get("recovered", False)) is not bool
                or p.get("estimated")
                or p.get("interpolated")
                or p.get("source") == "estimated"
            ):
                raise ValueError("Expected raw observations only")
            if p.get("recovered") and not 0.1 <= p["score"] <= 0.28:
                raise ValueError("Invalid low-confidence observation")
            if any(type(p[k]) is not int for k in ("x", "y", "w", "h")) or min(p["w"], p["h"]) <= 0:
                raise ValueError("Invalid rectangle")
        if baseline is not None:
            old = baseline[i]
            if any(row[k] != old[k] for k in ("ms", "pts", "cut", "gap")):
                raise ValueError(f"Timeline mismatch at frame {i}")
            prior, current = _boxes(old["players"]), _boxes(players)
            missing, extra = prior.keys() - current.keys(), current.keys() - prior.keys()
            if any(not box[-1] for box in missing | extra):
                raise ValueError(f"Measurements changed or missing at frame {i}")
            added += len(extra)
            removed += len(missing)
            newly_hidden += sum(prior[box] in old["visible"] for box in missing)
            for box in prior.keys() & current.keys():
                old_id, new_id = prior[box], current[box]
                old_to_new[old_id].add(new_id)
                new_to_old[new_id].add(old_id)
                newly_hidden += old_id in old["visible"] and new_id not in row["visible"]

        measured = _ids([p["id"] for p in players])
        shown, predicted = _ids(row["visible"]), _ids(row["estimates"])
        if row["cut"] or row["gap"] or not players:
            if pending:
                raise ValueError("Estimate crosses a reset")
            last_ms.clear()
        if shown - measured != predicted or not predicted <= last_ms.keys():
            raise ValueError(f"Unaccounted display IDs or unsupported estimates at frame {i}")
        if any(row["ms"] - last_ms[k] > 180 for k in pending | predicted):
            raise ValueError("Estimate exceeds the display bridge duration")
        last_ms.update(dict.fromkeys(measured, row["ms"]))
        pending.difference_update(measured)
        pending.update(predicted)
        original.append({p["id"] for p in players if not p.get("recovered")})
        raw.append(measured)
        visible.append(shown)
        recovered += sum(p.get("recovered", False) for p in players)
        estimates += len(predicted)

    if pending or not any(raw) or not any(visible):
        raise ValueError("Unresolved estimates or empty analysis")
    source, display = _continuity(frames, raw), _continuity(frames, visible)
    measured_visible = display["count"] - estimates
    result = Metrics(
        frames=len(frames),
        original=_continuity(frames, original),
        raw=source,
        visible=display,
        recovered=recovered,
        filtered=source["count"] - measured_visible,
        estimates=estimates,
        measured_visible=measured_visible,
    )
    if baseline is not None:
        result["newly_hidden"] = newly_hidden
        result["joins"] = sum(len(ids) > 1 for ids in new_to_old.values())
        result["splits"] = sum(len(ids) > 1 for ids in old_to_new.values())
    if added or removed:
        raise RecoveryMismatch(result, added, removed)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("--baseline", required=True, type=Path)
    baselines = {
        "f4fd004": {BASELINE_SHA256: HISTORICAL_SHORT},
        "1d9c360": {BASELINE_6B5: HISTORICAL_SHORT},
        "b1e6583": BASELINE_6B6,
    }
    parser.add_argument("--baseline-revision", choices=baselines, default="f4fd004")
    parser.add_argument("--historical-short", type=int, default=HISTORICAL_SHORT)
    parser.add_argument("--min-reduction", type=float, default=MIN_REDUCTION)
    parser.add_argument("--max-short", type=int)
    parser.add_argument("--max-interruptions", type=int)
    args = parser.parse_args(argv)

    try:
        data = args.baseline.read_bytes()
        reference = baselines[args.baseline_revision].get(sha256(data).hexdigest())
        if reference is None:
            raise ValueError(f"Baseline digest mismatch for {args.baseline_revision}")
        if (
            args.historical_short != HISTORICAL_SHORT
            or not MIN_REDUCTION <= args.min_reduction <= 1
        ):
            raise ValueError("Use the historical count and at least the required reduction")
        base = json.loads(data)["frames"]
        before = evaluate(base)
        delta = None
        try:
            after = evaluate(json.loads(args.analysis.read_text())["frames"], base)
        except RecoveryMismatch as exc:
            after, delta = exc.metrics, exc.delta
        current = before["visible"]["short"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"tracking_gate error: {exc}", file=sys.stderr)
        return 2

    visible = after["visible"]
    reduction = (reference - visible["short"]) / reference
    failures = ["recovered measurements changed"] if delta else []
    if visible["short"] >= current:
        failures.append("no short-gap improvement")
    if reduction < args.min_reduction:
        failures.append("below required reduction")
    for key, limit in (
        ("short", args.max_short),
        ("gaps", args.max_interruptions),
        ("flashes", 0),
    ):
        if limit is not None and visible[key] > limit:
            failures.append(f"visible {key} exceeds {limit}")
    for layer in ("original", "raw", "visible"):
        for key in ("tracks", "gaps", "short"):
            if after[layer][key] > before[layer][key]:
                failures.append(f"{layer} {key} increased")
    if after["filtered"] > before["filtered"]:
        failures.append("more filtered measurements")
    newly_hidden = after.pop("newly_hidden")
    if newly_hidden:
        failures.append("previously displayed measurements hidden")
    joins, splits = after.pop("joins"), after.pop("splits")
    if joins or splits:
        failures.append("identity joins or splits require independent labels")
    report = dict(
        recovery_delta=delta,
        joins=joins,
        splits=splits,
        before=before,
        after=after,
        newly_hidden=newly_hidden,
        reference=reference,
        reduction=round(reduction, 4),
        gate_passed=not failures,
        failures=failures,
    )
    print(json.dumps(report, separators=(",", ":")))
    return 2 if delta else int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
