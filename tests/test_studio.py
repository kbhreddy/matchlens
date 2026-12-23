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
        from studio.controls import Layout
        from studio.renderer import INK, TEAMS
        surface = self.pg.Surface((1120, 820))
        view, _ = Layout(surface.get_size()).projection(self.seq.pitch)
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

    def test_dead_ball_is_hollow_and_labelled(self):
        from studio.controls import Layout
        from studio.renderer import INK
        surface = self.pg.Surface((1120, 820))
        view, _ = Layout(surface.get_size()).projection(self.seq.pitch)
        frame = self.seq.frames[70]
        centre = tuple(map(round, view.project(frame.ball.position)))
        self.renderer.draw(surface, frame, labels=False)
        live = self.pg.image.tobytes(surface, "RGB")
        self.assertEqual(surface.get_at(centre), self.pg.Color(INK))
        self.renderer.draw(surface, replace(frame, ball=replace(frame.ball, alive=False)), labels=False)
        self.assertNotEqual(surface.get_at(centre), self.pg.Color(INK))
        self.assertNotEqual(live, self.pg.image.tobytes(surface, "RGB"))

    def test_dead_ball_status_text_in_both_modes(self):
        from studio import renderer
        from studio.controls import Controls
        from tracking.playback import Playback
        frame = self.seq.frames[70]
        dead = replace(frame, ball=replace(frame.ball, alive=False))
        missing = replace(dead, ball=BallObservation(None, "missing", alive=False))

        def shown_text(f, mode):
            controls = Controls(Playback(self.seq, 70))
            controls.set_mode(mode)
            seen = []
            with patch.object(renderer, "draw_segments",
                              side_effect=lambda _s, segs, _p: seen.extend(t for t, *_ in segs)):
                self.renderer.draw(self.pg.Surface((1120, 820)), f, controls=controls)
            return seen

        self.assertIn("Ball dead (held)", shown_text(dead, "tactical"))
        fan = shown_text(dead, "fan")
        self.assertIn("Ball out of play", fan)
        self.assertTrue(any(t.startswith("All ") for t in fan))  # coverage line stays
        self.assertNotIn("Ball out of play", shown_text(missing, "fan"))
        self.assertNotIn("Ball out of play", shown_text(frame, "fan"))

    def test_restart_spot_marked_only_during_stoppage(self):
        from studio.controls import Layout
        from tracking.playback import Playback
        frames = list(self.seq.frames[60:64])
        for i, f in enumerate(frames):
            frames[i] = replace(f, ball=replace(f.ball, alive=i == 3))
        seq = replace(self.seq, frames=tuple(frames))
        surface = self.pg.Surface((1120, 820))
        view, _ = Layout(surface.get_size()).projection(seq.pitch)
        spot = view.project(frames[3].ball.position)
        playback = Playback(seq, 1)
        self.renderer.draw(surface, frames[1], labels=False, playback=playback)
        marked = self.pg.image.tobytes(surface, "RGB")
        # Same stoppage, but play never resumes inside the clip: no spot to mark.
        flat = replace(seq, frames=tuple(replace(f, ball=replace(f.ball, alive=False)) for f in frames))
        self.renderer.draw(surface, flat.frames[1], labels=False, playback=Playback(flat, 1))
        unmarked = self.pg.image.tobytes(surface, "RGB")
        self.assertNotEqual(marked, unmarked)
        # The difference is at the restart spot, not at the held ball.
        width = surface.get_width()
        x, y = map(round, spot)
        diff = [(i // 3) % width for i in range(0, len(marked), 3) if marked[i:i + 3] != unmarked[i:i + 3]]
        rows = [(i // 3) // width for i in range(0, len(marked), 3) if marked[i:i + 3] != unmarked[i:i + 3]]
        self.assertLess(abs(sum(diff) / len(diff) - x), 40)
        self.assertLess(abs(sum(rows) / len(rows) - y), 40)
        # Once play resumes the marker is gone.
        self.assertIsNone(self.renderer.restart_for(seq.frames, 3, None))

    def test_raised_ball_casts_shadow_at_ground_point(self):
        from studio.renderer import draw_ball
        flat, raised = (self.pg.Surface((80, 80)) for _ in range(2))
        for s in (flat, raised):
            s.fill((200, 220, 200))
        draw_ball(flat, (40, 50), 6)
        draw_ball(raised, (40, 50), 6, height=2.0, scale=8)
        self.assertNotEqual(flat.get_at((40, 50)), raised.get_at((40, 50)))
        self.assertEqual(raised.get_at((40, 50 - round(2.0 * 8 * .6))), flat.get_at((40, 50)))
        held, held_high = (self.pg.Surface((80, 80)) for _ in range(2))
        draw_ball(held, (40, 50), 6, dead=True)
        draw_ball(held_high, (40, 50), 6, dead=True, height=2.0, scale=8)
        self.assertEqual(self.pg.image.tobytes(held, "RGB"), self.pg.image.tobytes(held_high, "RGB"))

    def test_resizing_and_label_toggle(self):
        screen = self.pg.Surface((1120, 820))
        frame = self.seq.frames[70]
        self.renderer.draw(screen, frame)
        labelled = self.pg.image.tobytes(screen, "RGB")
        cached = self.renderer.background
        self.renderer.draw(screen, frame, False)
        self.assertIs(self.renderer.background, cached)
        self.assertNotEqual(labelled, self.pg.image.tobytes(screen, "RGB"))
        from studio.controls import Layout
        self.renderer.draw(self.pg.Surface((540, 400)), self.seq.frames[304])
        self.assertEqual(self.renderer.background.get_size(), Layout((540, 400)).bounds.size)
        self.renderer.draw(self.pg.Surface((200, 160)), frame)

    def test_event_loop(self):
        from studio import app
        pg = self.pg
        events = [pg.event.Event(pg.KEYDOWN, key=pg.K_l),
                  pg.event.Event(pg.WINDOWRESIZED), pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE)]
        with patch.dict(os.environ, SDL_VIDEODRIVER="dummy"), \
                patch.object(pg.event, "wait", side_effect=events), \
                patch.object(pg.event, "get", return_value=[]), \
                patch("studio.app.present", wraps=app.present) as flip:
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
        from studio.controls import Layout
        p = Playback(replace(self.seq, frames=(first, second)))
        screen = self.pg.Surface((1200, 860))
        view, _ = Layout(screen.get_size()).projection(self.seq.pitch)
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

    def test_view_modes_switch_by_key_and_header(self):
        from studio.controls import Controls, Layout
        from tracking.playback import Playback
        pg = self.pg
        for size in [(480, 350), (1200, 860)]:
            layout = Layout(size)
            c = Controls(Playback(self.seq, 180, clock=lambda: 0), self.seq.pitch)
            self.assertEqual((c.mode, c.labels), ("tactical", True))
            c.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_m), layout)
            self.assertEqual((c.mode, c.labels), ("fan", False))
            c.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_l), layout)
            self.assertTrue(c.labels)
            c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1,
                                    pos=layout.modes["tactical"].center), layout)
            self.assertEqual(c.mode, "tactical")
            c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1,
                                    pos=layout.modes["fan"].center), layout)
            self.assertEqual(c.mode, "fan")
            self.assertIsNone(c.selected)
            for mode in ("fan", "tactical"):
                c.set_mode(mode)
                c.selected = "H07"
                for index in (180, 200, 304):
                    c.playback.seek_frame(index)
                    self.renderer.draw(pg.Surface(size), c.playback.frame, c.labels, c.playback, c)
        with self.assertRaises(ValueError):
            c.set_mode("broadcast")

    def test_layout_regions_stay_separate(self):
        from studio.controls import Layout
        for size in [(480, 350), (540, 400), (839, 700), (840, 620), (1200, 860), (1920, 1080)]:
            layout = Layout(size)
            window = self.pg.Rect(0, 0, *size)
            header = [layout.help_button, layout.synthetic, layout.mode_track]
            for i, rect in enumerate(header):
                self.assertTrue(window.contains(rect), size)
                self.assertLessEqual(rect.bottom, layout.header)
                self.assertEqual(rect.collidelist(header[i + 1:]), -1, size)
            self.assertGreater(layout.mode_track.left, layout.pad + 100, size)
            for panel in (layout.card, layout.transport):
                self.assertTrue(window.contains(panel), size)
                self.assertFalse(panel.colliderect(layout.bounds), size)
            self.assertFalse(layout.card.colliderect(layout.transport))
            controls = list(layout.buttons.values())
            for button in controls:
                self.assertTrue(layout.transport.contains(button), size)
                self.assertFalse(button.colliderect(layout.rail), size)
                self.assertEqual(button.collidelist([b for b in controls if b is not button]), -1)
            self.assertTrue(layout.card.contains(layout.trail_button))
            self.assertTrue(layout.card.contains(layout.close))
            self.assertFalse(layout.trail_button.colliderect(layout.close))
            self.assertTrue(layout.panel.contains(layout.done))

    def test_hover_and_press_feedback(self):
        from studio.controls import Controls, Layout
        from tracking.playback import Playback
        pg = self.pg
        layout = Layout((1200, 860))
        p = Playback(self.seq, 180, clock=lambda: 0)
        c = Controls(p, self.seq.pitch)

        def move(pos):
            return c.handle(pg.event.Event(pg.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)),
                            layout)

        self.assertTrue(move(layout.buttons["play"].center))
        self.assertEqual(c.hover, "play")
        self.assertFalse(move(layout.buttons["play"].center))
        view, _ = layout.projection(self.seq.pitch)
        n05 = next(r for r in p.frame.players if r.track_id == "N05")
        self.assertTrue(move(tuple(map(round, view.project(n05.position)))))
        self.assertEqual((c.hover, c.hover_track), (None, "N05"))
        self.renderer.draw(pg.Surface((1200, 860)), p.frame, True, p, c)
        c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=layout.buttons["next"].center), layout)
        self.assertEqual((c.pressed, p.index), ("next", 181))
        self.assertTrue(c.handle(pg.event.Event(pg.MOUSEBUTTONUP, button=1,
                                                pos=layout.buttons["next"].center), layout))
        self.assertIsNone(c.pressed)
        c.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_h), layout)
        move(layout.buttons["play"].center)
        self.assertIsNone(c.hover)
        move(layout.done.center)
        self.assertEqual(c.hover, "done")
        self.assertTrue(c.handle(pg.event.Event(pg.WINDOWLEAVE), layout))
        self.assertIsNone(c.hover)

    def test_tabular_digits_keep_clock_width(self):
        from studio.theme import tabular_width
        self.assertEqual(tabular_width("00:11.111", 17), tabular_width("00:08.000", 17))

    def test_scene_has_no_alpha_channel(self):
        # macOS window surfaces carry an alpha channel. A scene inheriting that format
        # kept zero alpha and saved as transparent, so the scene base is explicitly RGB.
        from studio.renderer import Renderer, gradient
        self.assertEqual(gradient((40, 30), "#000000", "#ffffff").get_masks()[3], 0)
        renderer = Renderer(self.seq)
        surface = self.pg.Surface((900, 700), self.pg.SRCALPHA)
        renderer.draw(surface, self.seq.frames[180])
        self.assertTrue(renderer._scenes)
        for scene in renderer._scenes.values():
            self.assertEqual(scene.get_masks()[3], 0)
        for point in [(4, 300), (450, 330), (40, 680)]:
            self.assertEqual(surface.get_at(point).a, 255, point)

    def test_retina_scale_doubles_geometry_and_maps_pointer(self):
        from studio.controls import Controls, Layout
        from studio.renderer import Renderer
        from tracking.playback import Playback
        pg = self.pg
        one, two = Layout((1200, 860)), Layout((2400, 1720), 2)
        self.assertEqual(two.compact, one.compact)
        self.assertFalse(Layout((960, 700), 2).hidden)  # 480 × 350 points is the minimum
        self.assertTrue(Layout((958, 700), 2).hidden)
        for name in ("play", "speed", "restart"):
            a, b = one.buttons[name], two.buttons[name]
            self.assertLessEqual(abs(b.centerx - 2 * a.centerx), 2)
            self.assertLessEqual(abs(b.width - 2 * a.width), 1)
        self.assertEqual(two.px((100, 50)), (200, 100))
        p = Playback(self.seq, 180, clock=lambda: 0)
        c = Controls(p, self.seq.pitch)
        view, _ = two.projection(self.seq.pitch)
        n05 = next(r for r in p.frame.players if r.track_id == "N05")
        x, y = view.project(n05.position)
        c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(round(x / 2), round(y / 2))), two)
        self.assertEqual(c.selected, "N05")
        renderer = Renderer(self.seq, scale=2)
        renderer.draw(pg.Surface((2400, 1720)), p.frame, True, p, c)
        self.assertEqual(renderer.background.get_size(), two.bounds.size)

    def test_grabbing_the_knob_does_not_jump(self):
        from studio.controls import Controls, Layout
        from tracking.playback import Playback
        pg = self.pg
        layout = Layout((1200, 860))
        p = Playback(self.seq, 120, clock=lambda: 0)
        c = Controls(p)
        knob = layout.knob_x(p)
        c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(knob + 6, layout.rail.centery)), layout)
        self.assertEqual(p.index, 120)
        c.handle(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=(knob + 6, layout.rail.centery)), layout)
        self.assertEqual((p.index, c.grab, c.dragging), (120, None, False))
        c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(knob + 6, layout.rail.centery)), layout)
        c.handle(pg.event.Event(pg.MOUSEMOTION, pos=(knob + 6 + layout.rail.width // 10, 0),
                                rel=(0, 0), buttons=(1, 0, 0)), layout)
        c.handle(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=(knob + 6 + layout.rail.width // 10, 0)),
                 layout)
        self.assertIn(p.index, range(155, 159))  # a tenth of the rail is a tenth of 375 samples
        far = layout.rail.left + layout.rail.width * 3 // 4
        c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(far, layout.rail.centery)), layout)
        self.assertGreater(p.index, 250)

    def test_tooltip_delay_then_instant_neighbours(self):
        from studio.controls import Controls, Layout, TOOLTIP_DELAY
        from tracking.playback import Playback
        pg = self.pg
        now = [10.0]
        layout = Layout((1200, 860))
        p = Playback(self.seq, 180, clock=lambda: 0)
        c = Controls(p, self.seq.pitch, clock=lambda: now[0])
        view, _ = layout.projection(self.seq.pitch)

        def over(track):
            player = next(r for r in p.frame.players if r.track_id == track)
            return tuple(map(round, view.project(player.position)))

        def move(pos):
            c.handle(pg.event.Event(pg.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)), layout)

        move(over("N05"))
        self.assertFalse(c.tooltip_visible())
        self.assertAlmostEqual(c.wake(), TOOLTIP_DELAY)
        now[0] += TOOLTIP_DELAY
        self.assertTrue(c.tooltip_visible())
        self.assertIsNone(c.wake())
        move(layout.bounds.topleft)
        now[0] += .2
        move(over("H09"))
        self.assertTrue(c.tooltip_visible())
        move(layout.bounds.topleft)
        now[0] += 5
        move(over("N05"))
        self.assertFalse(c.tooltip_visible())

    def test_guide_entrance_only_for_pointer_and_motion_allowed(self):
        from studio.controls import Controls, Layout
        from studio.theme import pressed
        from tracking.playback import Playback
        pg = self.pg
        now = [0.0]
        layout = Layout((1200, 860))
        c = Controls(Playback(self.seq, 0, clock=lambda: 0), self.seq.pitch, clock=lambda: now[0])
        c.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_h), layout)
        self.assertEqual(c.guide_progress(), 1.0)
        c.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE), layout)
        c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=layout.help_button.center), layout)
        self.assertEqual((c.guide_progress(), c.wake()), (0.0, 0.0))
        self.renderer.draw(pg.Surface((1200, 860)), c.playback.frame, True, c.playback, c)
        now[0] += 1
        self.assertEqual(c.guide_progress(), 1.0)
        c.handle(pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE), layout)
        c.reduce_motion = True
        c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=layout.help_button.center), layout)
        self.assertEqual(c.guide_progress(), 1.0)
        rect = pg.Rect(0, 0, 100, 40)
        self.assertEqual(pressed(rect, "pressed").size, (97, 39))
        self.assertEqual(pressed(rect, "hover"), rect)

    def test_team_kits_sides_and_contrast(self):
        from studio.renderer import Renderer
        from studio.teams import Kit, REGISTRY, kits, label_color, needs_outline, sides
        teams = self.seq.teams
        self.assertEqual(kits(teams), {t: REGISTRY[t] for t in teams})
        self.assertEqual(kits(("Unlisted A", "Unlisted B"))["Unlisted A"].primary, "#00796e")
        supplied = {teams[0]: Kit("#c8102e", "#ffffff"), teams[1]: Kit("#d0122f", "#1b1b1b")}
        self.assertEqual(kits(teams, supplied)[teams[1]].primary, "#1b1b1b")  # clash resolved
        self.assertTrue(needs_outline("#ffffff"))
        self.assertFalse(needs_outline("#00796e"))
        self.assertEqual(label_color("#ffffff"), "#142c39")
        self.assertEqual(label_color("#00796e"), "#ffffff")
        self.assertEqual(sides(self.seq), {1: ("Northbank FC", "Harbour United")})
        # Second period with the teams switched ends: the left side follows the positions.
        mirrored = tuple(replace(f, period=2, frame_id=f.frame_id + 1000, players=tuple(
            replace(p, position=(105 - p.position[0], p.position[1]) if p.position else None)
            for p in f.players)) for f in self.seq.frames[:3])
        both = replace(self.seq, frames=self.seq.frames[:3] + mirrored)
        self.assertEqual(sides(both)[2], ("Harbour United", "Northbank FC"))
        white = {teams[1]: Kit("#ffffff", "#febe10")}
        renderer = Renderer(self.seq, colors=white)
        surface = self.pg.Surface((1120, 820))
        frame = self.seq.frames[70]
        renderer.draw(surface, frame, labels=False)
        from studio.controls import Layout
        view, _ = Layout(surface.get_size()).projection(self.seq.pitch)
        h = next(p for p in frame.players if p.team_id == teams[1])
        self.assertEqual(surface.get_at(tuple(map(round, view.project(h.position)))),
                         self.pg.Color("#ffffff"))

    def test_motion_blends_only_between_recorded_samples(self):
        from studio.motion import shown
        from tracking.playback import Playback
        now = [0]
        p = Playback(self.seq, 100, clock=lambda: now[0])
        a, b = self.seq.frames[100], self.seq.frames[101]
        n05 = lambda f: next(x.position for x in f.players if x.track_id == "N05")  # noqa: E731
        self.assertEqual(shown(p.frame, p).players["N05"], n05(a))  # paused: exact sample
        p.play()
        now[0] = 20_000_000  # 20 ms of a 40 ms interval
        p.update()
        self.assertEqual(p.index, 100)
        mid = shown(p.frame, p)
        self.assertAlmostEqual(mid.fraction, .5)
        for k in (0, 1):
            self.assertAlmostEqual(mid.players["N05"][k], (n05(a)[k] + n05(b)[k]) / 2)
        p.pause()
        self.assertEqual(shown(p.frame, p).players["N05"], n05(a))
        # H07 is missing from frame 200: frame 199 is never blended towards it.
        p = Playback(self.seq, 199, clock=lambda: now[0])
        p.play()
        now[0] += 30_000_000
        p.update()
        h07 = next(x.position for x in self.seq.frames[199].players if x.track_id == "H07")
        self.assertEqual(shown(p.frame, p).players["H07"], h07)
        # The ball is missing from frame 304: frame 303's ball is not blended towards it.
        p = Playback(self.seq, 303, clock=lambda: now[0])
        p.play()
        now[0] += 30_000_000
        p.update()
        self.assertEqual(shown(p.frame, p).ball, self.seq.frames[303].ball.position)
        # Recording gaps and period changes are never bridged.
        frames = list(self.seq.frames[:3])
        for change in ({"gap_before": True}, {"period": 2, "timestamp_us": 0}):
            seq = replace(self.seq, frames=(frames[0], replace(frames[1], **change), frames[2]))
            q = Playback(seq, 0, clock=lambda: now[0])
            q.play()
            now[0] += 10_000_000
            q.update()
            if q.index == 0 and not q.in_gap:
                self.assertEqual(shown(q.frame, q).fraction, 0.0)

    def test_every_track_moves_smoothly_through_the_whole_clip(self):
        """At a 120 Hz display: no frozen markers, no step faster than recorded, no bridging."""
        from math import dist
        from studio.motion import shown
        from tracking.playback import Playback
        frames = self.seq.frames

        def at(frame, t):
            return frame.ball.position if t == "ball" else next(
                (x.position for x in frame.players if x.track_id == t), None)

        now = [0]
        p = Playback(self.seq, clock=lambda: now[0])
        p.set_speed(2)
        p.play()
        prev, worst, frozen, checked = {}, 0.0, 0, 0
        while p.playing:
            now[0] += 8_333_333
            p.update()
            s = shown(p.frame, p)
            current = dict(s.players, **({"ball": s.ball} if s.ball else {}))
            i = p.index
            for t, pos in current.items():
                nxt = at(frames[i + 1], t) if i + 1 < len(frames) else None
                if nxt is None:
                    self.assertEqual(pos, at(frames[i], t))  # never drawn towards a missing sample
                if t not in prev:
                    continue
                ppos, pi = prev[t]
                segs = [dist(at(frames[k], t), at(frames[k + 1], t)) / .04
                        for k in range(pi, min(i + 1, len(frames) - 1))
                        if at(frames[k], t) and at(frames[k + 1], t)]
                allowed = max(segs, default=0) * 2 / 120
                if allowed > 1e-9:
                    checked += 1
                    worst = max(worst, dist(ppos, pos) / allowed)
                    if pi == i and nxt and dist(at(frames[i], t), nxt) > 0 and ppos == pos:
                        frozen += 1
            prev = {t: (pos, i) for t, pos in current.items()}
        self.assertGreater(checked, 15_000)
        self.assertEqual(frozen, 0)
        self.assertLess(worst, 1.001)

    def test_hit_testing_follows_drawn_markers_while_playing(self):
        from studio.controls import Controls, Layout
        from studio.motion import shown
        from tracking.playback import Playback
        pg = self.pg
        now = [0]
        layout = Layout((1200, 860))
        p = Playback(self.seq, 100, clock=lambda: now[0])
        c = Controls(p, self.seq.pitch)
        p.play()
        now[0] = 30_000_000
        p.update()
        view, _ = layout.projection(self.seq.pitch)
        point = tuple(map(round, view.project(shown(p.frame, p).players["H09"])))
        c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=point), layout)
        self.assertEqual(c.selected, "H09")

    def test_frame_pacer_keeps_an_even_beat(self):
        from studio.app import Pacer
        t = [0.0]
        pacer = Pacer(120, clock=lambda: t[0])
        self.assertTrue(pacer.due())
        pacer.done(.2)  # one slow frame (scene rebuild) is ignored
        self.assertEqual(pacer.rate, 120)
        self.assertAlmostEqual(pacer.remaining(), 1 / 120)
        for _ in range(80):
            t[0] = pacer.next
            pacer.done(.004)
        self.assertEqual(pacer.rate, 120)
        for _ in range(200):
            t[0] = pacer.next
            pacer.done(.0078)  # sustained near the 8.3 ms budget
        self.assertEqual(pacer.rate, 60)
        for _ in range(400):
            t[0] = pacer.next
            pacer.done(.016)
        self.assertEqual(pacer.rate, 60)  # never below 60
        t[0] += 5  # window dragged or machine asleep
        pacer.done(.004)
        self.assertAlmostEqual(pacer.remaining(), 1 / 60)

    def test_gap_runs_come_from_recorded_data(self):
        from studio.gaps import BALL, Coverage
        cov = Coverage(self.seq.frames)
        runs = {(r.subject, r.start, r.end) for r in cov.runs}
        self.assertEqual(runs, {("H07", 200, 214), (BALL, 304, 313)})
        h07 = cov.run_at("H07", 205)
        self.assertEqual(h07.team, "Harbour United")
        self.assertEqual(cov.duration_us(h07), 15 * 40_000)
        last, back = cov.last_and_next("H07", 205)
        self.assertEqual(last, self.seq.frames[199].timestamp_us)
        self.assertEqual(back, self.seq.frames[215].timestamp_us)
        self.assertIsNone(cov.run_at("N05", 205))

    def test_gap_fade_only_while_playing_and_only_at_recorded_samples(self):
        from studio.gaps import BALL, FADE_IN_US, Coverage
        from tracking.playback import Playback
        cov = Coverage(self.seq.frames)
        now = [0]
        p = Playback(self.seq, 199, clock=lambda: now[0])
        self.assertEqual(cov.opacity("H07", p), 1.0)   # paused: full strength
        p.play()
        p.update()
        a = cov.opacity("H07", p)
        self.assertGreaterEqual(a, .55)  # one sample before the gap
        self.assertEqual(cov.opacity("N05", p), 1.0)     # other players unaffected
        p.seek(p.times[215])
        p.play()
        p.update()
        self.assertEqual(cov.opacity("H07", p), .55)    # first sample back stays visible
        now[0] += FADE_IN_US * 1000
        p.update()
        self.assertEqual(cov.opacity("H07", p), 1.0)
        p.seek(p.times[302])
        p.play()
        p.update()
        self.assertLess(cov.opacity(BALL, p), 1.0)
        # Opacity rises monotonically through the fade in, never above 1.
        p.seek(p.times[215])
        p.play()
        values = []
        for _ in range(30):
            now[0] += 8_333_333
            p.update()
            values.append(cov.opacity("H07", p))
        self.assertEqual(values, sorted(values))

    def test_gap_notice_card_and_timeline_marks(self):
        from studio.controls import Controls, Layout
        from studio.gaps import BALL
        from tracking.playback import Playback
        pg = self.pg
        size = (1200, 860)
        screen = pg.Surface(size)
        layout = Layout(size)
        p = Playback(self.seq, 205)
        c = Controls(p, self.seq.pitch)
        c.selected = "H07"
        self.renderer.draw(screen, p.frame, True, p, c)
        # Card names the recorded times, not a position.
        notes = []
        orig = self.renderer.__class__._notice
        try:
            self.renderer.__class__._notice = lambda *a: notes.append(a)
            self.renderer.draw(screen, p.frame, True, p, c)
        finally:
            self.renderer.__class__._notice = orig
        self.assertEqual(len(notes), 1)
        # Timeline marks line up with recorded gap times.
        marks = self.renderer._gap_marks(screen, layout, p, 4)
        subjects = [run.subject for _, _, run in marks]
        self.assertEqual(sorted(subjects), sorted(["H07", BALL]))
        rail = layout.rail
        for left, right, run in marks:
            expected = rail.left + round(rail.width * p.times[run.start] / p.duration_us)
            self.assertEqual(left, expected)
            self.assertGreater(right, left)
        # Amber notice is drawn above the pitch while H07 is missing, and not otherwise.
        self.renderer.draw(screen, p.frame, True, p, c)
        view, _ = layout.projection(self.seq.pitch)
        y = round(view.project((0, 0))[1] - 2 * view.scale)
        row = [screen.get_at((x, y))[:3] for x in range(layout.bounds.left, layout.bounds.right)]
        self.assertTrue(any(px[0] > 200 and px[2] < 120 for px in row))
        p.seek(p.times[100])
        self.renderer.draw(screen, p.frame, True, p, c)
        row = [screen.get_at((x, y))[:3] for x in range(layout.bounds.left, layout.bounds.right)]
        self.assertFalse(any(px[0] > 200 and 140 < px[1] < 190 and px[2] < 100 for px in row))

    def test_hovered_and_selected_players_draw_on_top(self):
        from studio.controls import Controls, Layout
        from studio.motion import shown
        from tracking.playback import Playback
        size = (1200, 860)
        screen = self.pg.Surface(size)
        layout = Layout(size)
        p = Playback(self.seq, 180)
        c = Controls(p, self.seq.pitch)
        order = []
        import studio.renderer as r
        real = r.blit_disc
        def spy(surface, point, radius, color, *a, **k):
            order.append(color)
            return real(surface, point, radius, color, *a, **k)
        r.blit_disc = spy
        try:
            c.hover_track = "N11"
            self.renderer.draw(screen, p.frame, True, p, c)
        finally:
            r.blit_disc = real
        kit = self.renderer.kits["Northbank FC"].primary
        markers = [col for col in order if col in (kit, self.renderer.kits["Harbour United"].primary)]
        self.assertEqual(len(markers), 22)
        self.assertEqual(markers[-1], kit)  # N11 is a Northbank player and is drawn last

    def test_extra_redraws_do_not_postpone_playback(self):
        from studio.app import Pacer
        pacer = Pacer(60, clock=lambda: 0)
        for _ in range(100):
            pacer.done(.002)
        self.assertAlmostEqual(pacer.remaining(), 1 / 60)

    def test_interpolation_requires_short_synthetic_interval(self):
        from studio.motion import shown
        from tracking.playback import Playback
        a, b = self.seq.frames[:2]
        for after in (replace(b, timestamp_us=900000), replace(b, gap_before=True),
                      replace(b, period=2), replace(b, players=(replace(b.players[0], player_id="7"),),
                                                   ball=replace(b.ball, status="estimated"))):
            p = Playback(replace(self.seq, frames=(a, after)), clock=lambda: 0)
            p.play()
            p.seek(20000)
            display = shown(a, p)
            self.assertEqual(display.players[a.players[0].track_id], a.players[0].position)
            self.assertEqual(display.ball, a.ball.position)

    def test_hover_does_not_follow_a_player_after_seeking(self):
        from studio.controls import Controls, Layout
        from tracking.playback import Playback
        p = Playback(self.seq)
        c = Controls(p, self.seq.pitch)
        layout = Layout((1200, 860))
        view, _ = layout.projection(self.seq.pitch)
        player = p.frame.players[4]
        pos = view.project(player.position)
        c.handle(self.pg.event.Event(self.pg.MOUSEMOTION, pos=pos), layout)
        self.assertEqual(c.hover_track, player.track_id)
        p.seek_frame(180)
        c.refresh_hover(layout)
        self.assertNotEqual(c.hover_track, player.track_id)

    def test_gap_fade_does_not_cross_halftime(self):
        from studio.gaps import Coverage
        from tracking.playback import Playback
        a, b, c = self.seq.frames[214:217]
        frames = (a, replace(b, period=2), replace(c, period=2))
        p = Playback(replace(self.seq, frames=frames), 1, clock=lambda: 0)
        p.play()
        self.assertEqual(Coverage(frames).opacity("H07", p), 1.0)

    def test_seek_handle_reaches_both_endpoints(self):
        from studio.controls import Controls, Layout
        from tracking.playback import Playback
        pg = self.pg
        layout = Layout((540, 400))
        p = Playback(self.seq)
        c = Controls(p)
        for sign, endpoint, target in [(1, layout.rail.right, p.duration_us),
                                      (-1, layout.rail.left, 0)]:
            p.seek_frame(187)
            start = (layout.knob_x(p) + sign * 7, layout.rail.centery)
            c.handle(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=start), layout)
            c.handle(pg.event.Event(pg.MOUSEBUTTONUP, button=1,
                                    pos=(endpoint, layout.rail.centery)), layout)
            self.assertEqual(p.position_us, target)

    def test_clock_rounding_at_minute_boundary(self):
        from studio.renderer import clock
        self.assertEqual(clock(59_960_000, True), "01:00.0")
        self.assertEqual(clock(59_999_999), "01:00.000")
