"""Offline integration checks for the pinned five-match sample. Run from the release root."""

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from batch import MatchKey, analyze_batch
from export import validate_batch_export, validate_export, write_batch_export, write_export
from loader import DATA_DIR, load_match_with_events
from passing import analyze_passes
from shots import timeline

REVISION = "4b73468fc5b0f1950f9f66fada70ad3a4f9327cb"


def check(ok, message):
    if not ok:
        raise SystemExit(f"Verification failed: {message}")


def verify_inputs(root):
    manifest = Path(__file__).parent / "data/checksums.sha256"
    keys = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split()
        path = root / name
        check(path.is_file(), f"missing {path}. See data/SOURCE.md")
        check(hashlib.sha256(path.read_bytes()).hexdigest() == digest, f"checksum for {name}")
        if name.startswith("events/"):
            keys.append(MatchKey(2, 27, int(path.stem)))
    check(len(set(keys)) == len(keys) == 5, "expected five distinct fixtures")
    return keys


def verify_events(result, events, passing):
    shots = [e for e in events if e["type"]["id"] == 16 and e["period"] < 5]
    passes = [e for e in events if e["type"]["id"] == 30 and e["period"] < 5]
    check([r.event_id for r in result.shots] == [e["id"] for e in shots], "shot IDs")
    check([r["event_id"] for r in passing["passes"]] == [e["id"] for e in passes], "pass IDs")
    for team, summary in zip((result.home, result.away), passing["teams"]):
        expected = math.fsum(e["shot"]["statsbomb_xg"] for e in shots if e["team"]["id"] == team.team_id)
        check(math.isclose(team.xg, expected, rel_tol=1e-12), "team xG")
        rows = [e["pass"] for e in passes if e["team"]["id"] == team.team_id]
        check(summary["attempts"] == len(rows), "team attempts")
        check(summary["completed"] == sum("outcome" not in p for p in rows), "team completions")
        pairs = Counter()
        for e in passes:
            p = e["pass"]
            if e["team"]["id"] == team.team_id and "outcome" not in p and "recipient" in p:
                a, b = e["player"]["id"], p["recipient"]["id"]
                if a != b:
                    pairs[a, b] += 1
        actual = {(r["sender"], r["recipient"]): r["weight"] for r in summary["edges"]}
        check(actual == pairs and sum(pairs.values()) == summary["network_passes"], "pass network")
    print(f'{result.match_id} verified ({len(shots)} shots, {len(passes)} passes)')


def verify(root, output, plots):
    keys = verify_inputs(root)
    reports = []
    for key in keys:
        result, events = load_match_with_events(*key, root)
        check((result.competition_id, result.competition) == (2, "Premier League"),
              f"unexpected competition for pinned fixture {key.match_id}")
        passing = analyze_passes(result, events)
        verify_events(result, events, passing)
        timeline(result)
        path = output / f"{key.match_id}.json"
        write_export(result, path, source_revision=REVISION)
        doc = json.loads(path.read_text(encoding="utf-8"))
        validate_export(doc)
        reports.append(doc)
        if plots:
            from plots import write_report
            from pass_plots import write_pass_report
            write_report(result, output / f"shots-{key.match_id}")
            write_pass_report(result, passing, output / f"passes-{key.match_id}")

    batch = analyze_batch(list(reversed(keys)) + keys, root, team_id=22)
    check(batch.status == "complete" and len(batch.totals) == 1, "Leicester filter")
    team = batch.totals[0]
    check((team.matches, team.shots, team.official_goals) == (5, 72, 8), "Leicester totals")
    for label, selection in [("complete", batch),
                             ("partial", analyze_batch(keys + [MatchKey(2, 27, 0)], root))]:
        path = output / f"{label}.json"
        write_batch_export(selection, path, source_revision=REVISION)
        doc = json.loads(path.read_text(encoding="utf-8"))
        validate_batch_export(doc)
        check(doc["status"] == label and doc["matches"] == reports, f"{label} batch")
    print("All release checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--plots", action="store_true", help="Also render both reports per match")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        verify(args.data_dir, Path(tmp), args.plots)
