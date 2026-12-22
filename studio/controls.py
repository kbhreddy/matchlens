"""Shared transport layout and input handling for the Studio."""

from math import dist

import pygame as pg

from tracking.playback import SPEEDS
from .pitch import Projection


class Layout:
    def __init__(self, size):
        w, h = size
        self.compact = w < 840 or h < 620
        self.hidden = w < 480 or h < 350
        self.height = 92 if self.compact else 108
        self.pad = 16 if self.compact else 30
        self.rail = pg.Rect(self.pad, h - self.height, w - 2 * self.pad, 26)
        self.y = h - (24 if self.compact else 43)
        self.header, self.legend = (42, 38) if self.compact else (60, 54)
        self.help_button = pg.Rect(0, 0, 92 if self.compact else 172, 30 if self.compact else 34)
        self.help_button.midright = w - self.pad, self.header // 2
        self.close = pg.Rect(0, 0, 28, 28)
        self.close.midright = w - self.pad, self.header + self.legend // 2
        self.trail_button = pg.Rect(0, 0, 76 if self.compact else 110, 28)
        self.trail_button.midright = self.close.left - 6, self.close.centery
        self.panel = pg.Rect(0, 0, min(580, w - 24), min(458, h - 24))
        self.panel.center = w // 2, h // 2
        self.done = pg.Rect(self.panel.right - 78, self.panel.top + 10, 62, 30)
        self.bounds = pg.Rect(0, self.header + self.legend, w,
                              h - self.header - self.legend - self.height)
        self.buttons = {}
        for name, offset, width in (("restart", -112, 70), ("prev", -52, 38),
                                    ("play", 0, 48), ("next", 52, 38), ("speed", 112, 68)):
            button = pg.Rect(0, 0, width, 44 if name == "play" and not self.compact else 38)
            button.center = w // 2 + offset, self.y
            self.buttons[name] = button

    def projection(self, pitch):
        view = Projection.fit(pitch, tuple(self.bounds))
        return view, max(4, min(18, round(view.scale * 1.35)))

    def pick(self, pitch, frame, point):
        view, radius = self.projection(pitch)
        candidates = [(dist(point, view.project(player.position)), player.track_id)
                      for player in frame.players if player.position is not None]
        distance, track = min(candidates, default=(float("inf"), None))
        return track if distance <= max(8, radius + 2) else None

    def seek_time(self, x, duration):
        return round(duration * (x - self.rail.left) / self.rail.width)


class Controls:
    def __init__(self, playback, pitch=None):
        self.playback = playback
        self.labels = True
        self.pitch = pitch
        self.selected = None
        self.trails = True
        self.help_open = False
        self.dragging = False
        self.resume = False

    def _command(self, name):
        p = self.playback
        if name == "play":
            if p.playing:
                p.pause()
            else:
                p.play()
        elif name == "restart":
            p.seek_frame(0)
        elif name in ("prev", "next"):
            p.step(1 if name == "next" else -1)
        elif name == "labels":
            self.labels = not self.labels
        elif name in ("speed", "slower", "faster"):
            index = SPEEDS.index(p.speed)
            if name == "speed":
                index = (index + 1) % len(SPEEDS)
            elif name == "slower":
                index = max(0, index - 1)
            else:
                index = min(len(SPEEDS) - 1, index + 1)
            p.set_speed(SPEEDS[index])

    def handle(self, event, layout):
        """Return True if the display needs refreshing."""
        p = self.playback
        if event.type == pg.WINDOWFOCUSLOST or (layout.hidden and not self.help_open):
            self.dragging = False
            return False
        key = event.key if event.type == pg.KEYDOWN else None
        click = event.type == pg.MOUSEBUTTONDOWN and event.button == 1
        help_keys = (pg.K_h, pg.K_SLASH, pg.K_QUESTION)
        if self.help_open:
            if (key in (pg.K_ESCAPE, *help_keys)
                    or click and (layout.done.collidepoint(event.pos)
                                  or not layout.panel.collidepoint(event.pos))):
                self.help_open = False
                if self.resume and p.position_us < p.duration_us:
                    p.play()
                return True
            return False
        if not self.dragging and (key in help_keys
                                  or click and layout.help_button.collidepoint(event.pos)):
            self.resume = p.playing
            p.pause()
            self.help_open = True
            return True
        if not self.dragging:
            if key == pg.K_t or (self.selected and click and layout.trail_button.collidepoint(event.pos)):
                self.trails = not self.trails
                return True
            if self.selected and click and layout.close.collidepoint(event.pos):
                self.selected = None
                return True
            if click and self.pitch and layout.bounds.collidepoint(event.pos):
                if not p.in_gap:
                    self.selected = layout.pick(self.pitch, p.frame, event.pos)
                return True
        if event.type == pg.KEYDOWN and not self.dragging:
            keys = {pg.K_SPACE: "play", pg.K_r: "restart", pg.K_l: "labels",
                    pg.K_LEFT: "prev", pg.K_RIGHT: "next", pg.K_MINUS: "slower",
                    pg.K_EQUALS: "faster", pg.K_PLUS: "faster", pg.K_KP_PLUS: "faster",
                    pg.K_KP_MINUS: "slower"}
            if event.key in keys:
                self._command(keys[event.key])
                return True
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            for name, button in layout.buttons.items():
                if button.collidepoint(event.pos):
                    self._command(name)
                    return True
            if layout.rail.inflate(16, 0).collidepoint(event.pos):
                self.dragging = True
                self.resume = p.playing
                p.pause()
                p.seek(layout.seek_time(event.pos[0], p.duration_us))
                return True
        if self.dragging and (event.type == pg.MOUSEMOTION or
                              (event.type == pg.MOUSEBUTTONUP and event.button == 1)):
            p.seek(layout.seek_time(event.pos[0], p.duration_us))
            if event.type == pg.MOUSEBUTTONUP:
                self.dragging = False
                if self.resume and p.position_us < p.duration_us:
                    p.play()
            return True
        return False
