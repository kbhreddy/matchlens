"""MatchLens CLI. Defaults to Leicester City vs Chelsea, 2015-12-14."""

import argparse
import sys
from pathlib import Path

# Preserve the original import surface for V1 callers.
from analysis import SHOOTOUT_PERIOD, summarize_shots
from batch import MatchKey, analyze_batch, local_keys
from export import ExportError, write_batch_export, write_export
from loader import DATA_DIR, find_match, load_json, load_match, load_match_with_events
from models import MatchDataError, MatchResult

COMPETITION_ID = 2
SEASON_ID = 27
MATCH_ID = 3754013


def print_report(result: MatchResult):
    home, away = result.home, result.away
    print("MatchLens: match analysis")
    print(f"{result.competition} {result.season}, {result.date}")
    print(f"Final score: {home.name} {home.official_goals}-{away.official_goals} {away.name}")
    print(f"Total events: {result.total_events}")
    print(f"Shootout events excluded: {result.shootout_events}")
    print()
    for team in (home, away):
        print(f"{team.name}: {team.shots} shots, {team.goals} shot goals, xG {team.xg:.2f}")
        if team.coverage_warning:
            print(f"  Warning: {team.coverage_warning}")
    if result.score_warning:
        print("\n" + result.score_warning)


def _match_key(value):
    try:
        competition, season, match = map(int, value.split(":"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Expected COMPETITION:SEASON:MATCH") from exc
    return MatchKey(competition, season, match)


def _run_batch(args):
    keys = args.fixture
    if args.match_id:
        keys = [MatchKey(args.competition_id, args.season_id, mid) for mid in args.match_id]
    if not keys:
        keys = local_keys(args.competition_id, args.season_id, args.data_dir)
    result = analyze_batch(keys, args.data_dir, team_id=args.team_id)
    if args.export_json is not None:
        write_batch_export(result, args.export_json, source_revision=args.source_revision)
    print(f"Batch {result.status}: {len(result.matches)} matches, {len(result.failures)} failures")
    for failure in result.failures:
        print(f"{failure.key}: {failure.reason}", file=sys.stderr)
    for match in result.matches:
        print(f"\nFixture {match.competition_id}:{match.season_id}:{match.match_id}")
        print_report(match)
    if result.totals:
        print("\nTeam totals by competition and season")
    for team in result.totals:
        print(f"{team.competition_id}:{team.season_id} {team.name} (ID {team.team_id}): "
              f"{team.matches} matches, {team.official_goals} official goals, "
              f"{team.shots} shots, {team.goals} shot goals, "
              f"xG {team.xg:.2f} ({team.missing_xg} missing)")
    return {"complete": 0, "partial": 3, "empty": 1, "failed": 1}[result.status]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--competition-id", type=int, default=COMPETITION_ID)
    parser.add_argument("--season-id", type=int, default=SEASON_ID)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--match-id", type=int, action="append",
                           help="Repeat to analyze multiple matches in the selected season")
    selection.add_argument("--fixture", type=_match_key, action="append", metavar="C:S:M",
                           help="Repeat competition:season:match IDs across seasons")
    parser.add_argument("--team-id", type=int, help="Filter batch or discover local team matches")
    parser.add_argument("--batch", action="store_true", help="Use batch output even for one match")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--export-json", type=Path, metavar="FILE",
                        help="Save validated JSON to a new file")
    parser.add_argument("--source-revision", help="Verified source revision for the export")
    parser.add_argument("--shot-report", type=Path, metavar="NEW_DIRECTORY",
                        help="Write a single-match PNG, shot CSV and JSON timeline")
    parser.add_argument("--pass-report", type=Path, metavar="NEW_DIRECTORY",
                        help="Write pass maps, networks and detailed JSON for one match")
    parser.add_argument("--pass-json", type=Path, metavar="FILE",
                        help="Write passing data without requiring plotting packages")
    parser.add_argument("--events-json", type=Path, metavar="FILE",
                        help="Write single-match football events and player/team counts")
    args = parser.parse_args(argv)
    if args.source_revision is not None and args.export_json is None:
        parser.error("--source-revision requires --export-json")
    try:
        if args.batch or args.fixture or args.team_id is not None or len(args.match_id or []) > 1:
            if args.events_json:
                parser.error("--events-json requires a single match without batch flags")
            if args.pass_report or args.pass_json:
                parser.error("Passing analysis requires a single match without batch flags")
            if args.shot_report:
                parser.error("--shot-report requires a single match. Use --match-id without batch flags")
            return _run_batch(args)
        match_id = args.match_id[0] if args.match_id else MATCH_ID
        result, events = load_match_with_events(args.competition_id, args.season_id, match_id, args.data_dir)
        if args.events_json:
            from football_events import analyze_events, write_events_json
            report = analyze_events(result, events)
        if args.pass_report or args.pass_json:
            from passing import analyze_passes, write_pass_json
            passes = analyze_passes(result, events)
        if args.export_json is not None:
            write_export(result, args.export_json, source_revision=args.source_revision)
        if args.events_json:
            write_events_json(report, args.events_json)
        if args.shot_report:
            from plots import write_report
            write_report(result, args.shot_report)
        if args.pass_report or args.pass_json:
            if args.pass_json:
                write_pass_json(passes, args.pass_json)
            if args.pass_report:
                from pass_plots import write_pass_report
                write_pass_report(result, passes, args.pass_report)
    except (MatchDataError, ExportError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print_report(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
