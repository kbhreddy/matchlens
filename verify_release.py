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
from football_events import analyze_events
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


def verify_football_events(result, events):
    """Rebuild credits from numeric codes in the checksum-pinned local sample."""
    report = analyze_events(result, events)
    check(result.season == "2015/2016" and report["coverage"] == "bounded", "event coverage")
    expected = {}
    totals, players = Counter(), Counter()
    simple = {9: "clearances", 10: "interception_attempts", 17: "pressures",
              21: "fouls_won", 22: "fouls_committed", 8: "offsides"}
    restarts = {61: "corners_taken", 62: "free_kicks_taken", 63: "goal_kicks",
                65: "kick_offs", 67: "throw_ins", 88: "penalties_taken"}
    for e in events:
        if e["period"] == 5:
            continue
        kind, tid = e["type"]["id"], e["team"]["id"]
        pid = e.get("player", {}).get("id")
        credits = {}
        if kind in simple:
            credits[simple[kind]] = pid
        if kind == 2:
            credits["ball_recovery_attempts"] = pid
            if e.get("ball_recovery", {}).get("recovery_failure"):
                credits["failed_recoveries"] = pid
        if kind == 4 and e["duel"]["type"]["id"] == 11:
            credits["tackle_attempts"] = pid
            outcome = e["duel"]["outcome"]["id"]
            check(outcome in (4, 13, 14, 16, 17), "unexpected tackle outcome")
            credits["tackles_successful" if outcome in (4, 16, 17) else "tackles_lost"] = pid
        if kind == 6 and not e.get("block", {}).get("offensive"):
            credits["defensive_blocks"] = pid
        if kind in (16, 30):
            data = e["shot" if kind == 16 else "pass"]
            subtype = data.get("type", {}).get("id")
            if subtype in restarts:
                credits[restarts[subtype]] = pid
            if kind == 30 and subtype == 64:
                credits["interception_passes"] = pid
            if data.get("outcome", {}).get("id") == 76:
                credits["offsides"] = data["recipient"]["id"]
        if kind == 19:
            credits["substitutions"] = pid
            credits["substitutes_on"] = e["substitution"]["replacement"]["id"]
        if kind in (22, 24):
            card = e.get("foul_committed" if kind == 22 else "bad_behaviour", {}).get("card")
            if card:
                check(card["id"] == 7, "expected only yellow cards in pinned sample")
                credits["yellow_cards"] = pid
        if credits:
            expected[e["id"]] = credits
            for key, player in credits.items():
                totals[tid, key] += 1
                players[tid, player, key] += 1

    check([r["event_id"] for r in report["events"]] == list(expected), "football event IDs")
    for row in report["events"]:
        check(row["credits"] == expected[row["event_id"]], "source event credits")
    for team in report["teams"]:
        tid = team["team_id"]
        check(not team["unattributed"] and not team["staff_sanctions"], "player coverage")
        check({p["player_id"] for p in team["players"]} ==
              {pid for t, pid, _ in players if t == tid}, "player IDs")
        for key, count in team["counts"].items():
            if key == "corners_awarded":
                check(count is None, "corner awards unavailable")
                continue
            check(count == totals[tid, key], f"team {key}")
            for p in team["players"]:
                check(p["counts"][key] == players[tid, p["player_id"], key], f"player {key}")


def verify(root, output, plots):
    keys = verify_inputs(root)
    reports = []
    for key in keys:
        result, events = load_match_with_events(*key, root)
        check((result.competition_id, result.competition) == (2, "Premier League"),
              f"unexpected competition for pinned fixture {key.match_id}")
        passing = analyze_passes(result, events)
        verify_football_events(result, events)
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
