"""Pure projection checks plus optional off-screen Pygame rendering."""

import importlib.metadata
import os
import unittest
from dataclasses import replace
from math import dist
from unittest.mock import patch

from studio.__main__ import DEMO, main
from studio.pitch import Projection, markings
from tracking import load_synthetic
from tracking.models import BallObservation, PitchDimensions


class PitchTests(unittest.TestCase):
    def test_centred_uniform_scale_and_inverse(self):
        for width, height in [(1200, 580), (651, 889), (600, 400)]:
            pitch = PitchDimensions(104, 70)
            view = Projection.fit(pitch, (15, 60, width, height))
            self.assertEqual(view.project((52, 35)), (15 + width / 2, 60 + height / 2))
            for p in [(0, 0), (104, 70), (0, 70), (104, 0), (-1, 35)]:
                x, y = view.project(p)
                self.assertTrue(15 < x < width + 15 and 60 < y < height + 60)
                self.assertLess(dist(view.unproject((x, y)), p), 1e-10)
            centre = view.project((52, 35))
            for p in [(61.15, 35), (52, 44.15)]:
                self.assertAlmostEqual(dist(view.project(p), centre), 9.15 * view.scale)

    def test_penalty_arcs_meet_boxes_and_face_inward(self):
        lines = list(markings(PitchDimensions(105, 68)))
        arcs = [line for line in lines if len(line) > 20]
        self.assertEqual(len(arcs), 2)
        for arc, spot, edge in zip(arcs, (11, 94), (16.5, 88.5)):
            self.assertAlmostEqual(arc[0][0], edge)
            self.assertAlmostEqual(arc[-1][0], edge)
            for point in arc:
                self.assertAlmostEqual(dist(point, (spot, 34)), 9.15)
                self.assertTrue(16.5 <= point[0] <= 88.5)


@unittest.skipUnless("pygame-ce" in importlib.metadata.packages_distributions().get("pygame", []),
                     "optional studio graphics")
class StudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        from studio.renderer import Renderer, font, pg
        cls.pg = pg
        pg.font.init()
        cls.addClassCleanup(pg.font.quit)
        cls.addClassCleanup(font.cache_clear)
        cls.seq = load_synthetic(DEMO)
        cls.renderer = Renderer(cls.seq)

    def test_reject_non_demo_source(self):
        from studio.renderer import Renderer
        with self.assertRaises(ValueError):
            Renderer(replace(self.seq, source="Metrica Sports"))

    def test_markers_and_explicit_gaps(self):
        from studio.renderer import INK, TEAMS
        surface = self.pg.Surface((1120, 820))
        view = Projection.fit(self.seq.pitch, (0, 114, 1120, 646))
        frame = self.seq.frames[70]
        self.renderer.draw(surface, frame, labels=False)
        ball = tuple(map(round, view.project(frame.ball.position)))
        self.assertEqual(surface.get_at(ball), self.pg.Color(INK))
        for player in frame.players:
            pt = tuple(map(round, view.project(player.position)))
            color = TEAMS[self.seq.teams.index(player.team_id)]
            self.assertEqual(surface.get_at(pt), self.pg.Color(color))
        empty = replace(frame, ball=BallObservation(None, "missing"),
                        players=(replace(player, position=None, status="missing"),))
        self.renderer.draw(surface, empty)
        self.assertNotEqual(surface.get_at(ball), self.pg.Color(INK))
        self.assertNotEqual(surface.get_at(pt), self.pg.Color(color))

    def test_resizing_and_label_toggle(self):
        screen = self.pg.Surface((1120, 820))
        frame = self.seq.frames[70]
        self.renderer.draw(screen, frame)
        labelled = self.pg.image.tobytes(screen, "RGB")
        cached = self.renderer.background
        self.renderer.draw(screen, frame, False)
        self.assertIs(self.renderer.background, cached)
        self.assertNotEqual(labelled, self.pg.image.tobytes(screen, "RGB"))
        self.renderer.draw(self.pg.Surface((540, 400)), self.seq.frames[304])
        self.assertEqual(self.renderer.background.get_size(), (540, 278))
        self.renderer.draw(self.pg.Surface((200, 160)), frame)

    def test_event_loop(self):
        pg = self.pg
        events = [pg.event.Event(pg.KEYDOWN, key=pg.K_l),
                  pg.event.Event(pg.WINDOWRESIZED), pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE)]
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy"), \
                patch.object(pg.event, "wait", side_effect=events), \
                patch.object(pg.event, "get", return_value=[]), \
                patch.object(pg.display, "flip", wraps=pg.display.flip) as flip:
            try:
                main(["--frame", "200"])
                self.assertEqual(flip.call_count, 3)
            finally:
                pg.font.init()

    def test_keyboard_and_mouse_transport(self):
        from studio.controls import Controls, Layout
        from tracking.playback import Playback
        pg = self.pg
        p = Playback(self.seq, clock=lambda: 0)
        controls = Controls(p)
        layout = Layout((1120, 820))

        def press(key):
            controls.handle(pg.event.Event(pg.KEYDOWN, key=key), layout)

        def click(name):
            controls.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1,
                                           pos=layout.buttons[name].center), layout)

        press(pg.K_SPACE)
        self.assertTrue(p.playing)
        click("next")
        self.assertEqual((p.index, p.playing), (1, False))
        press(pg.K_LEFT)
        self.assertEqual(p.index, 0)
        press(pg.K_RIGHT)
        click("play")
        press(pg.K_EQUALS)
        self.assertEqual((p.speed, p.index, p.playing), (1.5, 1, True))
        click("speed")
        self.assertEqual(p.speed, 2)
        press(pg.K_MINUS)
        press(pg.K_r)
        self.assertEqual((p.speed, p.index, p.playing), (1.5, 0, True))
        click("play")
        self.assertFalse(p.playing)
        press(pg.K_l)
        self.assertFalse(controls.labels)

    def test_timeline_drag_clamp_resume_and_replay(self):
        from studio.controls import Controls, Layout
        from tracking.playback import Playback
        pg = self.pg
        for size in [(480, 350), (1200, 860)]:
            layout = Layout(size)
            p = Playback(self.seq, clock=lambda: 0)
            controls = Controls(p)

            def drag(kind, x):
                controls.handle(pg.event.Event(kind, button=1, pos=(x, layout.rail.centery)), layout)

            for running in (False, True):
                if running:
                    p.play()
                drag(pg.MOUSEBUTTONDOWN, layout.rail.centerx)
                self.assertEqual((p.index, p.playing), (187, False))
                drag(pg.MOUSEMOTION, -100)
                self.assertEqual(p.index, 0)
                drag(pg.MOUSEBUTTONUP, layout.rail.centerx)
                self.assertEqual((p.index, p.playing), (187, running))
            drag(pg.MOUSEBUTTONDOWN, layout.rail.left)
            drag(pg.MOUSEBUTTONUP, size[0] + 30)
            self.assertEqual((p.index, p.playing), (374, False))
            p.play()
            self.assertEqual((p.index, p.playing), (0, True))

    def test_recording_gap_hides_previous_sample(self):
        from tracking.playback import Playback
        from studio.renderer import TEAMS
        first = self.seq.frames[0]
        second = replace(self.seq.frames[1], timestamp_us=500000, gap_before=True)
        p = Playback(replace(self.seq, frames=(first, second)))
        screen = self.pg.Surface((1200, 860))
        view = Projection.fit(self.seq.pitch, (0, 114, 1200, 638))
        pt = tuple(map(round, view.project(first.players[0].position)))
        self.renderer.draw(screen, first, False, p)
        self.assertEqual(screen.get_at(pt), self.pg.Color(TEAMS[0]))
        p.seek(250000)
        self.renderer.draw(screen, first, False, p)
        self.assertNotEqual(screen.get_at(pt), self.pg.Color(TEAMS[0]))

    def test_select_resize_missing_and_clear(self):
        from studio.controls import Controls, Layout
        from tracking.playback import Playback
        pg = self.pg
        p = Playback(self.seq, 180)
        c = Controls(p, self.seq.pitch)

        def click(point):
            return c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=point), layout)

        for size in [(1200, 860), (480, 350)]:
            layout = Layout(size)
            view, _ = layout.projection(self.seq.pitch)
            player = next(row for row in p.frame.players if row.track_id == "H07")
            point = tuple(map(round, view.project(player.position)))
            click(point)
            self.assertEqual(c.selected, "H07")
            click(layout.trail_button.center)
            self.assertFalse(c.trails)
            c.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_t), layout)
            self.assertTrue(c.trails)
            p.seek_frame(200)
            self.renderer.draw(pg.Surface(size), p.frame, True, p, c)
            self.assertEqual(c.selected, "H07")
            click(point)
            self.assertIsNone(c.selected)
            p.seek_frame(180)
            click(point)
            click(layout.close.center)
            self.assertIsNone(c.selected)

    def test_guide_is_modal_and_restores_playback(self):
        from studio.controls import Controls, Layout
        from tracking.playback import Playback
        pg = self.pg
        p = Playback(self.seq, 110, clock=lambda: 0)
        c = Controls(p, self.seq.pitch)
        layout = Layout((480, 350))
        p.play()
        c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=layout.help_button.center), layout)
        self.assertTrue(c.help_open)
        self.assertFalse(p.playing)
        self.renderer.draw(pg.Surface((480, 350)), p.frame, True, p, c)
        c.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_RIGHT), layout)
        self.assertEqual(p.index, 110)
        c.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE), layout)
        self.assertFalse(c.help_open)
        self.assertTrue(p.playing)
        p.pause()
        c.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_h), layout)
        c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=layout.done.center), layout)
        self.assertFalse(p.playing)
        self.assertFalse(c.help_open)
