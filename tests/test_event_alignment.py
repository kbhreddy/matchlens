"""Fabricated DFL-shaped records. No downloads or display required."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from tracking import idsse, idsse_events as feed, TrackingError, load_synthetic
from tracking.models import (PitchDimensions, PlayerObservation, PlayerProfile,
                             TrackingFrame, TrackingSequence)

TEAMS = {"h": "Home", "a": "Away"}
ROSTER = {key: PlayerProfile(key, team, key, key, str(i), None)
          for i, (key, team) in enumerate((("x", "Home"), ("y", "Home"), ("z", "Away")), 1)}
ROOT = Path(__file__).resolve().parents[1]


def clip():
    frames = []
    for i in range(26):
        pid = "x" if i < 12 else "y"
        player = PlayerObservation(pid, "Home", (1., 2.), "unknown", pid)
        frames.append(TrackingFrame(10000 + i, i * 40000, 1, (player,), None))
    return TrackingSequence("demo", idsse.SOURCE, "centre", PitchDimensions(105, 68),
                            tuple(TEAMS.values()), tuple(frames), 25, idsse.MATCH,
                            tuple(ROSTER.values()), (), feed.ORIGINS[1])


def event(eid, time, body):
    return (f'<Event EventId="{eid}" MatchId="{idsse.MATCH}" '
            f'EventTime="2023-05-27T15:30:{time}+02:00">{body}</Event>')


def xml(*rows):
    kickoff = event("start", "12.230", '<KickOff GameSection="firstHalf"><Play Team="h" Player="x"/></KickOff>')
    end = event("end", "30.000", '<FinalWhistle GameSection="firstHalf"/>')
    return ET.fromstring("<Feed>" + kickoff + "".join(rows) + end + "</Feed>")


def align(root, sequence=None):
    return feed._align(root, sequence or clip(), TEAMS, ROSTER)


class AlignmentTests(unittest.TestCase):
    def test_offset_order_boundaries_and_deletions(self):
        root = xml(event("last", "13.639", '<Offside Team="h" Player="y"/>'),
                   event("next", "13.640", '<Offside Team="h" Player="y"/>'),
                   event("b", "12.679", '<Foul TeamFouler="h" Fouler="x"/>'),
                   event("a", "12.679", '<Caution CardColor="yellow" CardRating="yellow" Team="h" Player="x"/>'),
                   event("del", "12.680", "<Delete/>"),
                   event("var", "12.720", "<PlayerNotSentOff/>"))
        rows = align(root)
        self.assertEqual([(r.event_id, r.frame_index) for r in rows],
                         [("start", None), ("a", 1), ("b", 1), ("last", 25)])
        self.assertEqual(rows[0].timestamp_us, -370000)
        self.assertEqual(rows[1].timestamp_us, 79000)
        s = clip()
        self.assertEqual([(r.event_id, r.frame_index) for r in align(root, replace(s, frames=s.frames[2:]))],
                         [("last", 23)])

    def test_substitution_log_never_moves_the_observed_change(self):
        for stamp, index in (("12.800", 5), ("13.200", 15)):
            root = xml(event("sub", stamp, '<Substitution Team="h" PlayerOut="x" PlayerIn="y"/>'))
            s = clip()
            row = align(root, s)[1]
            self.assertEqual((row.player_id, row.other_id, row.frame_index), ("x", "y", index))
            self.assertEqual(row.change_us, 480000)
            self.assertEqual(s.frames[11].players[0].track_id, "x")
            self.assertEqual(s.frames[12].players[0].track_id, "y")
            if index == 15:
                self.assertIsNone(align(root, replace(s, frames=s.frames[12:]))[0].change_us)

    def test_nested_restarts_and_duel_identities(self):
        root = xml(event("p", "12.640", '<Penalty Team="h"><ShotAtGoal Team="h" Player="x">'
                         '<SuccessfulShot/></ShotAtGoal></Penalty>'),
                   event("c", "12.800", '<CornerKick Team="a"><Play Team="a" Player="z"/></CornerKick>'),
                   event("d", "12.880", '<TacklingGame Type="air" Winner="x" WinnerTeam="h" '
                         'Loser="z" LoserTeam="a"/>'),
                   event("g", "12.900", '<GoalDisallowed Player="x" Team="h"/>'))
        rows = align(root)[1:]
        self.assertEqual([r.label for r in rows], ["Penalty goal", "Corner", "Aerial duel", "Goal disallowed"])
        self.assertEqual((rows[1].team_id, rows[2].player_id, rows[2].other_id), ("Away", "x", "z"))

    def test_invalid_evidence_fails_closed(self):
        offside = event("o", "12.600", '<Offside Team="h" Player="x"/>')
        for root in (xml(offside, offside), xml(offside.replace('Team="h"', 'Team="a"')),
                     xml(offside.replace(idsse.MATCH, "wrong")), xml(offside.replace("+02:00", ""))):
            with self.assertRaises(TrackingError):
                align(root)
        s = clip()
        for seq in (replace(s, period_start_utc=feed.ORIGINS[2]),
                    replace(s, frames=s.frames[:1] + s.frames[2:]),
                    replace(s, frames=(replace(s.frames[0], gap_before=True),))):
            with self.assertRaises(TrackingError):
                align(xml(), seq)
        with TemporaryDirectory() as directory:
            with self.assertRaises(TrackingError):
                feed.load_clip_events(directory, s)
            (Path(directory) / "events.xml").write_text("<Feed/>")
            with self.assertRaisesRegex(TrackingError, "original"):
                feed.load_clip_events(directory, s)
            with self.assertRaisesRegex(TrackingError, "J03WMX clip"):
                feed.load_clip_events(directory, load_synthetic(ROOT / "examples/tracking/demo.json"))

    def test_optional_missing_or_corrupt_feed_preserves_replay(self):
        from studio.__main__ import main
        from contextlib import redirect_stderr
        from io import StringIO
        with TemporaryDirectory() as tmp, patch("studio.__main__.ROOT", Path(tmp)), \
                patch("studio.__main__.load_koln_bayern", return_value=clip()), redirect_stderr(StringIO()):
            for args in (["--events"], ["--match", "koln-bayern", "--events"]):
                with self.assertRaises(SystemExit) as exc:
                    main(args)
                self.assertEqual(exc.exception.code, 2)
            try:
                import pygame as pg
            except ImportError:
                return
            if not getattr(pg, "IS_CE", False):
                return
            with patch("studio.app.run") as run:
                main(["--match", "koln-bayern"])
                self.assertIsNone(run.call_args.kwargs["events"])
                path = Path(tmp) / "data/raw/tracking/J03WMX/events.xml"
                path.parent.mkdir(parents=True)
                path.write_text("wrong")
                main(["--match", "koln-bayern"])
                self.assertIsNone(run.call_args.kwargs["events"])
