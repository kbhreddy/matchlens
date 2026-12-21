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
