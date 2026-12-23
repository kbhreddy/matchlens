import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from web_preview import ROOT, load_synthetic, preview_html, replay_payload


class BrowserPreviewTests(unittest.TestCase):
    def test_embedded_synthetic_replay(self):
        demo = load_synthetic(ROOT / "examples/tracking/demo.json")
        html = preview_html()
        encoded = html.split('id="clip">')[1].split("</script>")[0]
        self.assertEqual(json.loads(encoded), replay_payload(demo))
        self.assertEqual(len(demo.frames), 375)
        self.assertEqual((demo.pitch.length, demo.pitch.width), (105, 68))
        self.assertEqual({f.period for f in demo.frames}, {1})
        self.assertFalse(any(f.gap_before for f in demo.frames))
        self.assertIn("default-src 'none'", html)

    def test_script_terminator_is_inert(self):
        demo = load_synthetic(ROOT / "examples/tracking/demo.json")
        name = "</script><script>alert(1)</script>"
        with patch("web_preview.load_synthetic", return_value=replace(demo, teams=(*demo.teams, name))):
            html = preview_html()
        self.assertNotIn(name, html)
        self.assertIn(r"\u003c/script>", html)
