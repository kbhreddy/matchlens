"""Shot classification, timeline reconciliation and optional headless rendering."""

import csv
import json
import subprocess
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

from analysis import analyze_match
from export import ExportError, build_export
from plots import figure, positions, write_report
from shots import on_target, timeline, write_tables
from test_engine import fixture, shot


class ShotTests(unittest.TestCase):
    def test_target_outcomes(self):
        for outcome in ("Goal", "Saved", "Saved To Post"):
            self.assertIs(on_target(outcome), True)
        for outcome in ("Saved Off Target", "Post", "Off T", "Wayward", "Blocked"):
            self.assertIs(on_target(outcome), False)
        self.assertIsNone(on_target("Unknown"))

    def test_order_and_extra_time(self):
        events = [
            dict(shot("b"), index=4, minute=47, second=2),
            dict(shot("a"), index=3, minute=47, second=2),
            dict(shot("c", period=2), index=5, minute=46, second=1),
            dict(shot("d", period=4), minute=119),
            shot("excluded", period=5),
        ]
        result = analyze_match(fixture(), events)
        data = timeline(result)
        self.assertEqual([s["event_id"] for s in data["shots"]], list("abcd"))
        self.assertAlmostEqual(data["shots"][-1]["cumulative_xg"], result.home.xg)
        points, boundaries, end = positions(data)
        self.assertEqual(points, sorted(points))
        self.assertEqual(len(boundaries), 3)
        self.assertGreater(end, 120)

    def test_unknown_zero_and_missing(self):
        unknown = shot("a", xg=None, outcome="Unclassified")
        del unknown["location"], unknown["minute"]
        data = timeline(analyze_match(fixture(), [unknown, shot("b", xg=0)]))
        self.assertEqual(data["axis"], "shot_order")
        self.assertEqual(positions(data)[0], [1, 2])
        self.assertEqual([s["xg"] for s in data["shots"]], [None, 0])
        for key in ("unknown_outcomes", "missing_locations", "missing_xg", "on_target"):
            self.assertEqual(data["teams"][0][key], 1)

    def test_each_team_accumulates_independently(self):
        result = analyze_match(fixture(), [shot(xg=.3), shot("b", 2, xg=.5), shot("c", xg=.1)])
        rows = timeline(result)["shots"]
        self.assertEqual([r["cumulative_xg"] for r in rows], [.3, .5, .4])
        self.assertNotIn("event_index", build_export(result)["shots"][0])

    def test_empty(self):
        data = timeline(analyze_match(fixture(), []))
        self.assertEqual(data["shots"], [])
        self.assertEqual(positions(data)[2], 90)

    def test_tables(self):
        with TemporaryDirectory() as d:
            data = timeline(analyze_match(fixture(), [shot()]))
            write_tables(data, d)
            self.assertEqual(json.loads((Path(d) / "timeline.json").read_text()), data)
            with (Path(d) / "shots.csv").open() as stream:
                row, = csv.DictReader(stream)
            self.assertEqual((row["event_id"], row["x"], row["y"]), ("a", "100", "40"))


@unittest.skipUnless(find_spec("mplsoccer") and find_spec("matplotlib"), "optional plotting dependencies")
class RenderTests(unittest.TestCase):
    def test_orientation_and_marker_identity(self):
        missing = shot("absent")
        del missing["location"]
        result = analyze_match(fixture(), [
            dict(shot("penalty"), location=[108, 40]),
            dict(shot("wide", 2, xg=None), location=[110, 20]), missing])
        fig = figure(result, timeline(result))
        fields = fig.axes[1:]
        artists = {a.get_gid(): a for field in fields for a in field.collections if a.get_gid()}
        self.assertEqual(set(artists), {"penalty", "wide"})
        self.assertEqual(list(artists["penalty"].get_offsets()[0]), [40, 108])
        self.assertEqual(list(artists["wide"].get_offsets()[0]), [20, 110])
        for field in fields:
            self.assertFalse(field.yaxis_inverted())
            self.assertGreaterEqual(field.get_ylim()[1], 120)

    def test_empty_match_and_no_overwrite(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "report"
            result = analyze_match(fixture(), [])
            write_report(result, path)
            self.assertTrue((path / "shot-report.png").read_bytes().startswith(b"\x89PNG"))
            with self.assertRaises(ExportError):
                write_report(result, path)

    def test_cli(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            for name, records in [("matches/7/8.json", [fixture()]), ("events/99.json", [shot()])]:
                path = root / name
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps(records))
            script = Path(__file__).resolve().parents[1] / "match_analysis.py"
            run = subprocess.run([sys.executable, "-B", str(script), "--competition-id", "7",
                                  "--season-id", "8", "--match-id", "99", "--data-dir", d,
                                  "--shot-report", "report", "--export-json", "single.json"],
                                 cwd=d, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertTrue((root / "single.json").exists())
            self.assertEqual({p.name for p in (root / "report").iterdir()},
                             {"shots.csv", "timeline.json", "shot-report.png"})
