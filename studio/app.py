"""Window management and timestamp-driven playback."""

import subprocess
from time import perf_counter
import sys

import pygame as pg

from tracking.playback import Playback
from .controls import Controls, Layout
from .renderer import Renderer
from .theme import clear_caches


def present(window):
    window.flip()


def refresh_rate():
    try:
        rates = [r for r in pg.display.get_desktop_refresh_rates() if r]
    except pg.error:
        rates = []
    return max(30, min(120, rates[0] if rates else 60))


class Pacer:
    """Even frame cadence during playback.

    Frames are due on a fixed beat at the display refresh rate. If drawing takes
    most of the budget, the beat halves (120 to 60 Hz), which still divides the
    display rate evenly instead of drifting between refreshes.
    """

    def __init__(self, rate, clock=perf_counter):
        self.rate = rate
        self.clock = clock
        self.next = clock()
        self.cost = 0.0
        self.samples = 0

    @property
    def period(self):
        return 1 / self.rate

    def due(self):
        return self.clock() >= self.next

    def remaining(self):
        return max(0.0, self.next - self.clock())

    def done(self, cost):
        # One-off slow frames (rebuilding the cached scene after a resize) are not
        # a sign the beat is too fast; only a sustained average lowers it.
        if cost < 4 * self.period:
            self.cost = cost if not self.cost else .95 * self.cost + .05 * cost
            self.samples += 1
        if self.samples >= 60 and self.cost > .85 * self.period and self.rate > 60:
            self.rate //= 2
            self.cost, self.samples = 0.0, 0
        now = self.clock()
        # Extra UI redraws before the scheduled beat must not push playback
        # further into the future (for example, while hovering over the rail).
        if self.next > now:
            return
        self.next += self.period
        if self.next < now:  # fell behind (window drag, sleep): resynchronise
            self.next = now + self.period


def reduce_motion():
    """Follow macOS Reduce Motion: keep feedback, drop movement."""
    if sys.platform != "darwin":
        return False
    try:
        out = subprocess.run(["defaults", "read", "com.apple.universalaccess", "reduceMotion"],
                             capture_output=True, text=True, timeout=1)
        return out.stdout.strip() == "1"
    except (OSError, subprocess.SubprocessError):
        return False


def run(sequence, index, *, events=None, show_events=False):
    try:
        pg.display.init()
        pg.font.init()
        width, height = pg.display.get_desktop_sizes()[0]
        # High-DPI: on Retina the drawing surface has twice the window's points,
        # so text, curves and glass edges render at the display's native sharpness.
        window = pg.Window("MatchLens  /  Tactical Studio",
                           (min(1200, int(width * .9)), min(860, int(height * .85))),
                           resizable=True, allow_high_dpi=True)
        window.minimum_size = (480, 350)
        renderer = Renderer(sequence)
        playback = Playback(sequence, index)
        controls = Controls(playback, sequence.pitch, events=events)
        if show_events:
            controls.open_events()
        controls.reduce_motion = reduce_motion()
        pacer = Pacer(refresh_rate())
        dirty = True
        pointer = False
        while True:
            screen = window.get_surface()
            scale = screen.get_width() / max(1, window.size[0])
            renderer.scale = scale
            moving = playback.playing
            if dirty or (moving and pacer.due()):
                started = perf_counter()
                playback.update()
                layout = Layout(screen.get_size(), scale)
                controls.refresh_hover(layout)
                renderer.draw(screen, playback.frame, controls.labels, playback, controls)
                present(window)
                pacer.done(perf_counter() - started)
                dirty = False
            wake = controls.wake()
            if playback.playing:
                # Sleep until the next frame is due, not a fixed delay after the last one.
                remaining = pacer.remaining()
                event = pg.event.wait(max(1, round(remaining * 1000)))
            elif wake is not None:
                event = pg.event.wait(max(1, min(16, round(wake * 1000))))
                dirty = True
            else:
                event = pg.event.wait()
            # A resize may invalidate the previous window surface during wait().
            size = window.get_surface().get_size()
            layout = Layout(size, size[0] / max(1, window.size[0]))
            for action in [event, *pg.event.get()]:
                if action.type in (pg.QUIT, pg.WINDOWCLOSE):
                    return
                if action.type in (pg.WINDOWEXPOSED, pg.WINDOWSIZECHANGED,
                                   pg.WINDOWRESIZED, pg.WINDOWRESTORED):
                    dirty = True
                if (action.type == pg.KEYDOWN and action.key == pg.K_ESCAPE
                        and not controls.help_open and not controls.events_open):
                    return
                if controls.handle(action, layout):
                    dirty = True
            wanted = bool(controls.hover or controls.hover_track or controls.dragging)
            if wanted != pointer:
                pointer = wanted
                try:
                    pg.mouse.set_cursor(pg.SYSTEM_CURSOR_HAND if wanted else pg.SYSTEM_CURSOR_ARROW)
                except pg.error:
                    pass  # headless drivers have no cursor
    finally:
        clear_caches()
        pg.quit()
