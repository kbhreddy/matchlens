"""Shared transport layout and input handling for the Studio."""

import pygame as pg

from tracking.playback import SPEEDS


class Layout:
    def __init__(self, size):
        w, h = size
        self.compact = w < 840 or h < 620
        self.hidden = w < 480 or h < 350
        self.height = 92 if self.compact else 108
        self.pad = 16 if self.compact else 30
        self.rail = pg.Rect(self.pad, h - self.height, w - 2 * self.pad, 26)
        self.y = h - (24 if self.compact else 43)
        self.buttons = {}
        for name, offset, width in (("restart", -112, 70), ("prev", -52, 38),
                                    ("play", 0, 48), ("next", 52, 38), ("speed", 112, 68)):
            button = pg.Rect(0, 0, width, 44 if name == "play" and not self.compact else 38)
            button.center = w // 2 + offset, self.y
            self.buttons[name] = button

    def seek_time(self, x, duration):
        return round(duration * (x - self.rail.left) / self.rail.width)


class Controls:
    def __init__(self, playback):
        self.playback = playback
        self.labels = True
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
        if event.type == pg.WINDOWFOCUSLOST or layout.hidden:
            self.dragging = False
            return False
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
