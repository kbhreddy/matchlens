"""Portable adapter checks plus optional tests against the local official release."""

from hashlib import sha256
from math import dist
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree.ElementTree import fromstring

from studio.gaps import Coverage
from tracking import idsse, load_koln_bayern, TrackingError
from tracking.models import BallObservation, PitchDimensions, PlayerProfile
from tracking.playback import Playback
from tracking.trails import trail

ROOT = Path(__file__).resolve().parents[1] / "data/raw/tracking/J03WMX"


def fixture():
    """Two fabricated samples and one change of lineup."""
    teams = {"a": "Home", "b": "Away"}
    roster = {}
    xml = [f'<MetaData MatchId="{idsse.MATCH}"><PitchSize X="105" Y="68"/></MetaData>']
    for i in range(24):
        team = "a" if i < 12 else "b" if i < 23 else "BALL"
        pid = str(i)
        if team != "BALL":
            roster[pid] = PlayerProfile(pid, teams[team], pid, pid, pid, None)
        xml.append(f'<FrameSet GameSection="firstHalf" MatchId="{idsse.MATCH}" '
                   f'TeamId="{team}" PersonId="{pid}">')
        for j in (0, 1):
            if (i, j) in ((0, 1), (1, 0), (23, 1)):
                continue
            xy = '' if (i, j) == (2, 1) else ' X="0" Y="0"'
            xml.append(f'<Frame N="{10000+j}" T="2023-01-01T00:00:00.0{4*j}0+00:00"{xy}/>')
        xml.append('</FrameSet>')
    return ''.join(xml).encode(), (PitchDimensions(105, 68), teams, roster, ())


class AdapterTests(unittest.TestCase):
    def test_pitch_and_unclipped_coordinates(self):
        for x, y, expected in [(-52.5, 34, (0, 0)), (52.5, -34, (105, 68)), (53, 0, (105.5, 34))]:
            sample = fromstring(f'<Frame X="{x}" Y="{y}"/>')
            self.assertEqual(idsse._point(sample, PitchDimensions(105, 68)), expected)

    def test_substitution_and_explicit_missing_data(self):
        data, metadata = fixture()
        seq = idsse._clip(data, metadata, 1, 10000, 10002)
        a, b = seq.frames
        self.assertEqual(a.ball.position, (52.5, 34))
        self.assertIsNone(b.ball.position)
        self.assertEqual(b.timestamp_us, 40000)
        self.assertEqual(b.players[1].status, "missing")
        self.assertEqual([r.subject for r in Coverage(seq.frames, active_only=True).runs], ["2", "ball"])
        self.assertEqual(trail(seq.frames, 1, "0"), ())
        self.assertEqual(len(trail(seq.frames, 1, "1")), 1)

    def test_ball_status_is_preserved_not_guessed(self):
        data, metadata = fixture()
        head, ball = data.split(b'TeamId="BALL"')
        for flag, expected in ((b' BallStatus="0"', False), (b' BallStatus="1"', True), (b'', None)):
            tagged = head + b'TeamId="BALL"' + ball.replace(b'Y="0"/>', b'Y="0"' + flag + b'/>', 1)
            seq = idsse._clip(tagged, metadata, 1, 10000, 10002)
            self.assertIs(seq.frames[0].ball.alive, expected)
        with self.assertRaises(TrackingError):
            idsse._clip(head + b'TeamId="BALL"' + ball.replace(b'Y="0"/>', b'Y="0" BallStatus="2"/>', 1),
                        metadata, 1, 10000, 10002)

    @unittest.skipUnless(all((ROOT / f).is_file() for f in ("match.xml", "positions.xml")),
                         "Optional J03WMX files unavailable")
    def test_real_dead_ball_hold_and_restart(self):
        # First dead ball: held at one point for 283 samples, then the source jumps.
        seq = load_koln_bayern(ROOT, half=1, start=5, seconds=20)
        by_id = {f.frame_id: f for f in seq.frames}
        held = {by_id[n].ball.position for n in range(10132, 10415)}
        self.assertEqual(len(held), 1)
        self.assertTrue(all(by_id[n].ball.alive is False for n in range(10132, 10415)))
        self.assertTrue(by_id[10131].ball.alive and by_id[10415].ball.alive)
        self.assertGreater(dist(by_id[10414].ball.position, by_id[10415].ball.position), 5)

    def test_real_motion_blends_between_consecutive_samples_only_while_playing(self):
        from studio.motion import shown
        data, metadata = fixture()
        seq = idsse._clip(data.replace(b'.040+00:00" X="0"', b'.040+00:00" X="3"'), metadata, 1, 10000, 10002)
        moved = seq.frames[0].players[-1]
        self.assertNotEqual(moved.position, seq.frames[1].players[-1].position)
        playback = Playback(seq, clock=lambda: 0)
        playback.seek(20000)
        self.assertEqual(shown(playback.frame, playback).players[moved.track_id], moved.position)
        playback.play()
        playback.seek(20000)
        x, y = shown(playback.frame, playback).players[moved.track_id]
        self.assertAlmostEqual(x, moved.position[0] + 1.5)
        self.assertEqual(y, moved.position[1])

    def test_ball_height_and_no_blend_across_dead_ball(self):
        from dataclasses import replace
        from studio.motion import shown
        data, metadata = fixture()
        head, ball = data.split(b'TeamId="BALL"')
        seq = idsse._clip(head + b'TeamId="BALL"' + ball.replace(b'Y="0"/>', b'Y="0" Z="1.90"/>', 1),
                          metadata, 1, 10000, 10002)
        self.assertEqual(seq.frames[0].ball.height, 1.9)
        a = replace(seq.frames[0], ball=replace(seq.frames[0].ball, alive=False))
        b = replace(seq.frames[1], ball=BallObservation((60.0, 34.0), "unknown", 0.0, alive=True))
        playback = Playback(replace(seq, frames=(a, b)), clock=lambda: 0)
        playback.play()
        playback.seek(20000)
        self.assertEqual(shown(playback.frame, playback).ball, a.ball.position)
        b2 = replace(b, ball=replace(b.ball, alive=False))
        playback = Playback(replace(seq, frames=(a, b2)), clock=lambda: 0)
        playback.play()
        playback.seek(20000)
        self.assertEqual(shown(playback.frame, playback).ball, a.ball.position)

    def test_inconsistent_sources(self):
        data, metadata = fixture()
        for old, new in [(b'J03WMX', b'J03WN1'), (b'X="105"', b'X="104"'),
                         (b'.040+', b'.041+'), (b'PersonId="2"', b'PersonId="3"'),
                         (b'TeamId="a"', b'TeamId="b"')]:
            with self.subTest(old=old), self.assertRaises(TrackingError):
                idsse._clip(data.replace(old, new, 1), metadata, 1, 10000, 10002)

    def test_positions_verification_reused_only_for_unchanged_file(self):
        with TemporaryDirectory() as directory, \
                patch.object(idsse, "METADATA_SHA", sha256(b"meta").hexdigest()), \
                patch.object(idsse, "POSITIONS_SHA", sha256(b"good").hexdigest()), \
                patch.object(idsse, "_metadata"), patch.object(idsse, "_clip") as clip, \
                patch.object(idsse, "sha256", wraps=sha256) as digest:
            (Path(directory) / "match.xml").write_bytes(b"meta")
            positions = Path(directory) / "positions.xml"
            positions.write_bytes(b"good")
            load_koln_bayern(directory)
            load_koln_bayern(directory, start=60)
            self.assertEqual(digest.call_count, 3)  # two metadata checks, one positions check
            old = positions.stat()
            positions.write_bytes(b"evil")
            os.utime(positions, ns=(old.st_atime_ns, old.st_mtime_ns))
            with self.assertRaisesRegex(TrackingError, "original"):
                load_koln_bayern(directory)
            replacement = Path(directory) / "replacement"
            replacement.write_bytes(b"oops")
            os.utime(replacement, ns=(old.st_atime_ns, old.st_mtime_ns))
            replacement.replace(positions)
            with self.assertRaisesRegex(TrackingError, "original"):
                load_koln_bayern(directory)
            self.assertEqual(clip.call_count, 2)
            positions.write_bytes(b"good")
            clip.side_effect = lambda *_: positions.write_bytes(b"modified")
            with self.assertRaisesRegex(TrackingError, "changed during clip read"):
                load_koln_bayern(directory)

    def test_file_checks_and_limits(self):
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(TrackingError, "setup"):
                load_koln_bayern(directory)
            (Path(directory) / "match.xml").write_text("<wrong/>")
            with self.assertRaisesRegex(TrackingError, "original"):
                load_koln_bayern(directory)
            for options in [dict(half=3), dict(start=-1), dict(start=2829), dict(seconds=301)]:
                with self.assertRaises(TrackingError) as error:
                    load_koln_bayern(directory, **options)
                self.assertNotIn("original", str(error.exception))


@unittest.skipUnless((ROOT / "positions.xml").is_file(), "Optional J03WMX files unavailable")
class MatchTests(unittest.TestCase):
    def test_cli_and_rendering(self):
        try:
            import pygame as pg
        except ImportError:
            self.skipTest("Optional pygame-ce unavailable")
        if not getattr(pg, "IS_CE", False):
            self.skipTest("Requires pygame-ce")
        from studio.__main__ import main
        from studio.controls import Controls
        from studio.renderer import Renderer
        from studio.theme import text
        with patch("studio.app.run") as run:
            main(["--match", "koln-bayern", "--half", "2", "--start", "994", "--seconds", "2"])
        seq, index = run.call_args.args
        self.assertEqual(seq.frames[index].frame_id, 124850)
        pg.font.init()
        renderer = Renderer(seq)
        p = Playback(seq)
        c = Controls(p, seq.pitch)
        c.selected = "DFL-OBJ-0000IA"
        for i, size in [(0, (1200, 800)), (25, (480, 350))]:
            p.seek_frame(i)
            with patch("studio.renderer.text", wraps=text) as draw:
                renderer.draw(pg.Surface(size), p.frame, c.labels, p, c)
            labels = [call.args[1] for call in draw.call_args_list]
            self.assertIn("Bundesliga", labels)
            self.assertIn("Off pitch" if i else "Thomas Müller", labels)
            self.assertNotIn("Synthetic demo", labels)

    def test_kickoff(self):
        seq = load_koln_bayern(ROOT, seconds=1)
        self.assertEqual(len(seq.frames), 25)
        self.assertEqual(seq.teams, ("1. FC Köln", "FC Bayern München"))
        self.assertEqual(seq.frames[0].ball.position, (52.68, 34.17))
        self.assertEqual(seq.frames[0].ball.status, "unknown")
        self.assertEqual(seq.frames[0].frame_id, 10000)
        self.assertEqual(seq.period_start_utc, "2023-05-27T13:30:12.600+00:00")
        keeper = next(p for p in seq.profiles if p.player_id == seq.frames[0].players[0].player_id)
        self.assertEqual((keeper.name, keeper.shirt, keeper.position_code), ("Yann Sommer", "27", "TW"))

    def test_second_half_change_and_end(self):
        seq = load_koln_bayern(ROOT, half=2, start=994, seconds=2)
        self.assertEqual(Coverage(seq.frames, active_only=True).runs, [])
        playback = Playback(seq)
        playback.seek(960000)
        self.assertEqual(playback.frame.frame_id, 124874)
        self.assertEqual(playback.frame.timestamp_us, 994960000)
        self.assertEqual(len(trail(seq.frames, playback.index, "DFL-OBJ-J015S4")), 1)
        self.assertEqual(trail(seq.frames, playback.index, "DFL-OBJ-0000IA"), ())
        end = load_koln_bayern(ROOT, half=2, start=3010)
        self.assertEqual(end.frames[-1].frame_id, 175258)
        self.assertEqual(len(end.frames), 9)
