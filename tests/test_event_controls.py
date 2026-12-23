"""Offscreen event controls use fictional rows and the same geometry as rendering."""

import importlib.metadata
import unittest
from unittest.mock import patch

from studio.__main__ import DEMO
from tracking import load_synthetic
from tracking.idsse_events import ClipEvent
from tracking.playback import Playback


@unittest.skipUnless("pygame-ce" in importlib.metadata.packages_distributions().get("pygame", []),
                     "optional studio graphics")
class EventControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from studio.renderer import Renderer, pg
        from studio.theme import clear_caches
        cls.pg = pg
        pg.font.init()
        cls.addClassCleanup(pg.font.quit)
        cls.addClassCleanup(clear_caches)
        cls.sequence = load_synthetic(DEMO)
        cls.renderer = Renderer(cls.sequence)
        cls.rows = tuple(ClipEvent(str(i), "Foul", 1, idx*40000, idx, "Foul")
                         for i, idx in enumerate((12, 65, 66, 90, 110, 130, 160, 180, 255, 350)))

    def controls(self, scale=1, size=(480, 350)):
        from studio.controls import Layout, Controls
        self.layout = Layout(tuple(n * scale for n in size), scale)
        self.play = Playback(self.sequence, clock=lambda: 0)
        self.c = Controls(self.play, self.sequence.pitch, events=self.rows)
        self.renderer.scale = scale

    def key(self, key):
        self.c.handle(self.pg.event.Event(self.pg.KEYDOWN, key=key), self.layout)

    def click(self, point):
        pt = tuple(round(n / self.layout.scale) for n in point)
        for kind in (self.pg.MOUSEBUTTONDOWN, self.pg.MOUSEBUTTONUP):
            self.c.handle(self.pg.event.Event(kind, button=1, pos=pt), self.layout)

    def draw(self):
        self.renderer.draw(self.pg.Surface(self.layout.size), self.play.frame, True, self.play, self.c)

    def test_modal_input_isolation_resume_and_paused_seek(self):
        self.controls()
        p, c, pg = self.play, self.c, self.pg
        c.selected = "N05"
        p.play()
        self.key(pg.K_e)
        self.assertTrue(c.events_open)
        self.assertFalse(p.playing)
        for key in (pg.K_h, pg.K_SPACE, pg.K_RIGHT, pg.K_m):
            self.key(key)
        self.assertEqual((c.help_open, p.playing, p.index, c.mode), (False, False, 0, "tactical"))
        self.key(pg.K_ESCAPE)
        self.assertTrue(p.playing)
        self.click(self.layout.events_button.center)
        self.key(pg.K_DOWN)
        self.key(pg.K_RETURN)
        self.assertEqual((c.events_open, p.playing, p.index, c.selected), (False, False, 65, "N05"))
        self.key(pg.K_h)
        self.key(pg.K_e)
        self.assertTrue(c.help_open)
        self.assertFalse(c.events_open)

    def test_marker_click_group_paging_and_retina(self):
        for scale, size in ((1, (480, 350)), (2, (840, 620)), (2, (1200, 860))):
            self.controls(scale, size)
            layout, c, p = self.layout, self.c, self.play
            self.assertFalse(layout.events_button.colliderect(layout.buttons["speed"]))
            self.draw()
            self.click(layout.marker(self.rows[0], p))
            self.assertEqual(p.index, 12)
            self.click(layout.marker(self.rows[1], p))
            self.assertTrue(c.events_open)
            self.assertEqual(c.event_cursor, 1)
            self.draw()
            self.click(layout.page_next.center)
            self.assertEqual(c.event_page(layout), layout.page_size)
            self.draw()
            self.click(layout.event_rows[0].center)
            self.assertFalse(c.events_open)
            self.assertEqual(p.index, self.rows[layout.page_size].frame_index)
            self.click((layout.rail.left, layout.rail.centery))
            self.assertEqual(p.index, 0)

    def test_empty_disabled_and_unavailable(self):
        self.controls()
        pg, c = self.pg, self.c
        c.events = None
        self.key(pg.K_e)
        self.assertFalse(c.events_open)
        c.events = ()
        self.key(pg.K_e)
        self.draw()
        self.key(pg.K_RETURN)
        self.assertTrue(c.events_open)
        self.click(self.layout.done.center)
        c.events = (ClipEvent("early", "KickOff", 1, -370000, None, "Kickoff"),)
        self.key(pg.K_e)
        from studio.event_view import tabular
        with patch("studio.event_view.tabular", wraps=tabular) as stamp:
            self.draw()
            self.assertEqual(stamp.call_args.args[1], "−00:00.370")
        self.click(self.layout.event_rows[0].center)
        self.key(pg.K_RETURN)
        self.assertTrue(c.events_open)
        self.assertEqual(list(self.layout.marker_groups(c.events, self.play)), [])
        self.click((1, 1))
        self.assertFalse(c.events_open)

    def test_modal_backdrop_cached_and_hover_tooltip(self):
        from studio.event_view import event_backdrop
        self.controls()
        point = self.layout.marker(self.rows[0], self.play)
        self.c.handle(self.pg.event.Event(self.pg.MOUSEMOTION, pos=point), self.layout)
        self.assertEqual(self.c.hover, ("event", 0))
        self.draw()
        self.c.open_events()
        with patch("studio.renderer.event_backdrop", wraps=event_backdrop) as draw:
            self.draw()
            self.key(self.pg.K_DOWN)
            self.draw()
            self.assertEqual(draw.call_count, 1)
