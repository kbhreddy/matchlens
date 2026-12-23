"""Optional local evidence for 4E. No Studio event import or timing correction."""

from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from tracking import idsse

ROOT = Path(__file__).resolve().parents[1] / "data/raw/tracking/J03WMX"
EVENTS_SHA = "6f9741ea62e9dee35b604942e1dad2ac0a4dc3fce14ef2f3858aa12b74dafe00"


@unittest.skipUnless(all((ROOT / f).is_file() for f in ("events.xml", "match.xml", "positions.xml")),
                     "Optional J03WMX event, match and position files unavailable")
class IDSSEEventTests(unittest.TestCase):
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
