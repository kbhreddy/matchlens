"""Optional local verification against the pinned Bundesliga XML files."""

from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from tracking import idsse
from tracking.idsse_events import load_clip_events
from tracking.playback import Playback

ROOT = Path(__file__).resolve().parents[1] / "data/raw/tracking/J03WMX"
EVENTS_SHA = "6f9741ea62e9dee35b604942e1dad2ac0a4dc3fce14ef2f3858aa12b74dafe00"


@unittest.skipUnless(all((ROOT / f).is_file() for f in ("events.xml", "match.xml", "positions.xml")),
                     "Optional J03WMX event, match and position files unavailable")
class IDSSEEventTests(unittest.TestCase):
    def test_both_halves_goals_and_post_substitution_seeks(self):
        for half, start, label, expected_frame in ((1, 450, "Goal", 21735),
                                                   (2, 2090, "Penalty goal", 152615),
                                                   (2, 2570, "Goal", 164882)):
            with self.subTest(half=half, start=start):
                seq = idsse.load_koln_bayern(ROOT, half=half, start=start, seconds=30)
                goal, = [r for r in load_clip_events(ROOT, seq) if r.label == label]
                playback = Playback(seq)
                for _ in range(2):
                    playback.seek_frame(goal.frame_index)
                    self.assertEqual(playback.frame.frame_id, expected_frame)
                    self.assertTrue(0 <= goal.timestamp_us - playback.frame.timestamp_us < 40000)
                    self.assertIn(goal.player_id, {p.track_id for p in playback.frame.players})
                    playback.seek_frame(0)

    def test_substitution_frame_and_log_remain_distinct(self):
        seq = idsse.load_koln_bayern(ROOT, half=2, start=990, seconds=30)
        row, = [e for e in load_clip_events(ROOT, seq) if e.source_type == "Substitution"]
        self.assertEqual(row.player_id, "DFL-OBJ-0000IA")
        self.assertEqual(row.timestamp_us - row.change_us, 1920000)
        self.assertEqual(seq.frames[row.frame_index].frame_id, 124922)
        self.assertIn(row.other_id, {p.track_id for p in seq.frames[row.frame_index].players})
        self.assertNotIn(row.player_id, {p.track_id for p in seq.frames[row.frame_index].players})

    def test_feed_identity_and_clocks(self):
        xml = (ROOT / "events.xml").read_bytes()
        self.assertEqual(sha256(xml).hexdigest(), EVENTS_SHA)
        events = ET.fromstring(xml)
        self.assertEqual(len(events), 1715)
        self.assertEqual(len({e.attrib["EventId"] for e in events}), len(events))
        self.assertEqual({e.attrib["MatchId"] for e in events}, {idsse.MATCH})
        self.assertEqual(len(events.findall("Event/Delete")), 108)

        _, teams, roster, _ = idsse._metadata((ROOT / "match.xml").read_bytes())
        for e in events:
            self.assertIsNotNone(datetime.fromisoformat(e.attrib["EventTime"]).utcoffset())
            for node in e.iter():
                for field in ("Player", "Recipient", "PlayerIn", "PlayerOut", "Winner", "Loser"):
                    if field in node.attrib:
                        profile = roster[node.attrib[field]]
                        key = field + "Team" if field in ("Winner", "Loser") else "Team"
                        if field != "Recipient" and key in node.attrib:
                            self.assertEqual(profile.team_id, teams[node.attrib[key]])

        for half, section, offset in [(1, "firstHalf", -370), (2, "secondHalf", 30)]:
            clip = idsse.load_koln_bayern(ROOT, half=half, seconds=1)
            kickoff, = [e for e in events if e.find(f"KickOff[@GameSection='{section}']") is not None]
            delta = (datetime.fromisoformat(kickoff.attrib["EventTime"])
                     - datetime.fromisoformat(clip.period_start_utc))
            self.assertEqual(delta, timedelta(milliseconds=offset))
            kickoff_row, = load_clip_events(ROOT, clip)
            self.assertEqual(kickoff_row.frame_index, None if half == 1 else 0)
