"""Shared layout and input handling for the Studio.

Layout is the single source of geometry: the renderer draws into these
rectangles and the input handler hit-tests the same ones. Rectangles are in
device pixels; design values are in points and multiplied by the display
scale (2 on a Retina screen), so the layout looks the same at any density.
"""

from math import dist
from time import monotonic

import pygame as pg

from tracking.playback import SPEEDS
from .motion import shown
from .pitch import Projection

MODES = ("fan", "tactical")
TOOLTIP_DELAY = .4      # seconds before the first tooltip appears
TOOLTIP_WARM = .6       # later tooltips within this window appear at once
GUIDE_ENTER = .22       # seconds for the guide to materialise after a click


class Layout:
    def __init__(self, size, scale=1.0):
        w, h = size
        self.size = size
        self.scale = scale

        def u(v):
            return round(v * scale)

        self.u = u
        lw, lh = w / scale, h / scale  # logical size in points
        self.compact = c = lw < 840 or lh < 620
        self.hidden = lw < 480 or lh < 350
        self.pad = pad = u(12 if c else 24)
        self.header = u(40 if c else 56)
        self.gap = gap = u(6 if c else 12)
        hy = self.header // 2

        # Header, right to left: guide button, synthetic label, view mode switch.
        self.help_button = pg.Rect(0, 0, u(84 if c else 164), u(28 if c else 34))
        self.help_button.midright = w - pad, hy
        self.synthetic = pg.Rect(0, 0, u(104 if c else 128), u(24 if c else 28))
        self.synthetic.midright = self.help_button.left - u(8), hy
        fan, tactical = (u(44), u(70)) if c else (u(64), u(92))
        inset = u(3)
        track = pg.Rect(0, 0, fan + tactical + 2 * inset, u(28 if c else 34))
        if c:
            track.midright = self.synthetic.left - u(8), hy
        else:
            track.center = w // 2, hy
        self.mode_track = track
        self.modes = {"fan": pg.Rect(track.x + inset, track.y + inset, fan, track.height - 2 * inset),
                      "tactical": pg.Rect(track.x + inset + fan, track.y + inset, tactical,
                                          track.height - 2 * inset)}

        self.buttons = {}
        if c:
            dock = pg.Rect(pad, h - u(8) - u(92), w - 2 * pad, u(92))
            self.card = pg.Rect(pad, dock.top - gap - u(34), w - 2 * pad, u(34))
            self.transport = dock
            self.rail = pg.Rect(dock.left + u(16), dock.top + u(6), dock.width - u(32), u(24))
            self.info_y = dock.top + u(40)
            self.y = dock.top + u(68)
            sizes = (("restart", -98, 62, 28), ("prev", -46, 34, 30), ("play", 0, 38, 38),
                     ("next", 46, 34, 30), ("speed", 98, 56, 28))
            self.close = pg.Rect(0, 0, u(26), u(26))
            self.close.midright = self.card.right - u(6), self.card.centery
            self.trail_button = pg.Rect(0, 0, u(76), u(26))
            self.trail_button.midright = self.close.left - u(4), self.card.centery
        else:
            height = u(152)
            top = h - u(20) - height
            card_w = max(u(340), min(u(460), round(w * .34)))
            self.card = pg.Rect(pad, top, card_w, height)
            self.transport = pg.Rect(self.card.right + gap, top,
                                     w - pad - self.card.right - gap, height)
            t = self.transport
            self.y = t.top + u(42)
            self.rail = pg.Rect(t.left + u(24), t.top + u(78), t.width - u(48), u(26))
            self.info_y = t.top + u(122)
            sizes = (("restart", -116, 78, 34), ("prev", -54, 40, 40), ("play", 0, 50, 50),
                     ("next", 54, 40, 40), ("speed", 116, 66, 34))
            self.close = pg.Rect(0, 0, u(28), u(28))
            self.close.topright = self.card.right - u(12), self.card.top + u(14)
            self.trail_button = pg.Rect(0, 0, u(86), u(28))
            self.trail_button.midright = self.close.left - u(8), self.close.centery
        cx = self.transport.centerx
        for name, offset, bw, bh in sizes:
            button = pg.Rect(0, 0, u(bw), u(bh))
            button.center = cx + u(offset), self.y
            self.buttons[name] = button
        self.height = h - self.card.top  # full height of the lower chrome
        self.bounds = pg.Rect(0, self.header, w, self.card.top - gap - self.header)

        self.panel = pg.Rect(0, 0, min(u(640), w - u(24)), min(u(500), h - u(24)))
        self.panel.center = w // 2, h // 2
        self.small_panel = small = self.panel.width < u(560) or self.panel.height < u(420)
        self.done = pg.Rect(0, 0, u(64 if small else 76), u(28 if small else 32))
        self.done.topright = self.panel.right - u(14 if small else 20), self.panel.top + u(12 if small else 18)

        room = self.transport.right - self.buttons["speed"].right - u(18)
        self.events_button = pg.Rect(0, 0, min(u(96), room), u(28 if c else 34))
        self.events_button.midright = self.transport.right - u(12), self.y
        self.page_next = pg.Rect(0, 0, u(64), u(28))
        self.page_next.bottomright = self.panel.right - u(16), self.panel.bottom - u(12)
        self.page_prev = self.page_next.move(-u(70), 0)
        top = self.done.bottom + u(32)
        space = self.page_next.top - u(8) - top
        self.page_size = max(1, space // u(44 if small else 52))
        self.event_rows = [pg.Rect(self.panel.left + u(12), top + i * space // self.page_size,
                                   self.panel.width - u(24), space // self.page_size)
                           for i in range(self.page_size)]

    def marker(self, event, playback):
        x = self.rail.width * playback.times[event.frame_index] / max(1, playback.duration_us)
        return self.rail.left + round(x), self.rail.centery - self.u(10)

    def marker_groups(self, events, playback):
        """Keep crowded targets separate from the scrub lane. Groups open the list."""
        groups = []
        for i, row in enumerate(events):
            if row.frame_index is None:
                continue
            x, y = self.marker(row, playback)
            if not groups or x - groups[-1][0] >= self.u(24):
                groups.append((x, y, [i]))
            else:
                groups[-1][2].append(i)
        for x, y, indices in groups:
            yield (x, y, ("event", indices[0]) if len(indices) == 1 else ("group", tuple(indices)))

    def px(self, point):
        """Window points (mouse events) to device pixels."""
        if self.scale == 1:
            return point
        return round(point[0] * self.scale), round(point[1] * self.scale)

    def projection(self, pitch):
        view = Projection.fit(pitch, tuple(self.bounds))
        u = self.u
        return view, max(u(4), min(u(18), round(view.scale * 1.35)))

    def pick(self, pitch, frame, point, playback=None):
        """Nearest marker to point, measured where markers are drawn."""
        view, radius = self.projection(pitch)
        drawn = shown(frame, playback).players
        candidates = [(dist(point, view.project(position)), track)
                      for track, position in drawn.items()]
        distance, track = min(candidates, default=(float("inf"), None))
        return track if distance <= max(self.u(8), radius + self.u(2)) else None

    def seek_time(self, x, duration):
        return round(duration * (x - self.rail.left) / self.rail.width)

    def knob_x(self, playback):
        fraction = playback.position_us / max(1, playback.duration_us)
        return self.rail.left + round(self.rail.width * fraction)

    def hit(self, point, selected=False, guide=False):
        """Name the interactive element under point (device pixels)."""
        if guide:
            return "done" if self.done.collidepoint(point) else None
        if self.help_button.collidepoint(point):
            return "help"
        for name, rect in self.modes.items():
            if rect.collidepoint(point):
                return name
        if selected:
            if self.trail_button.collidepoint(point):
                return "trail"
            if self.close.collidepoint(point):
                return "close"
        for name, rect in self.buttons.items():
            if rect.collidepoint(point):
                return name
        if self.rail.inflate(self.u(16), 0).collidepoint(point):
            return "rail"
        return None


class Controls:
    def __init__(self, playback, pitch=None, clock=monotonic, *, events=None):
        self.playback = playback
        self.events = events  # None for unavailable, empty tuple for a verified quiet clip
        self.events_open = False
        self.event_cursor = 0
        self.labels = True
        self.pitch = pitch
        self.selected = None
        self.trails = True
        self.help_open = False
        self.dragging = False
        self.resume = False
        self.mode = "tactical"
        self.hover = None        # interactive element under the pointer
        self.hover_track = None  # player under the pointer
        self.pressed = None
        self.pointer = None      # last pointer position in device pixels
        self.grab = None         # (pointer x, position) when the knob itself was grabbed
        self.clock = clock
        self.reduce_motion = False
        self.tip_at = 0.0
        self.warm_until = 0.0
        self.guide_opened = None  # time the guide was opened by pointer, for its entrance

    def set_mode(self, mode):
        """Fan view hides track IDs; tactical view shows them. L still overrides."""
        if mode not in MODES:
            raise ValueError(f"unknown view mode {mode!r}")
        self.mode = mode
        self.labels = mode == "tactical"

    # ---- timing -------------------------------------------------------
    def tooltip_visible(self, now=None):
        now = self.clock() if now is None else now
        return self.hover_track is not None and now >= self.tip_at

    def guide_progress(self, now=None):
        """0 to 1 through the guide's entrance; 1 when settled or opened by keyboard."""
        if self.guide_opened is None:
            return 1.0
        now = self.clock() if now is None else now
        return min(1.0, (now - self.guide_opened) / GUIDE_ENTER)

    def wake(self, now=None):
        """Seconds until the display must redraw without input, or None."""
        now = self.clock() if now is None else now
        if self.help_open and self.guide_progress(now) < 1:
            return 0.0
        if self.hover_track is not None and now < self.tip_at:
            return self.tip_at - now
        return None

    # ---- commands -----------------------------------------------------
    def open_events(self):
        if self.events is None or self.help_open or self.events_open or self.dragging:
            return
        self.resume = self.playback.playing
        self.playback.pause()
        self.events_open = True
        self.hover = self.hover_track = self.pressed = None
        self.event_cursor = next((i for i, row in enumerate(self.events)
                                  if row.frame_index is not None and row.frame_index >= self.playback.index),
                                 max(0, len(self.events) - 1))

    def event_page(self, layout):
        return self.event_cursor // layout.page_size * layout.page_size

    def _event_hit(self, pos, layout):
        if self.events_open:
            if layout.done.collidepoint(pos):
                return "done"
            first = self.event_page(layout)
            if first and layout.page_prev.collidepoint(pos):
                return "page_prev"
            if first + layout.page_size < len(self.events) and layout.page_next.collidepoint(pos):
                return "page_next"
            for i, rect in enumerate(layout.event_rows, first):
                if i < len(self.events) and self.events[i].frame_index is not None and rect.collidepoint(pos):
                    return ("event", i)
        elif layout.events_button.collidepoint(pos):
            return "events"
        elif layout.rail.centery - layout.u(18) <= pos[1] < layout.rail.centery - layout.u(4):
            for x, _, target in layout.marker_groups(self.events, self.playback):
                if -layout.u(12) <= pos[0] - x < layout.u(12):
                    return target
        return None

    def _choose_event(self, index):
        if not self.events or self.events[index].frame_index is None:
            return False
        self.playback.pause()
        self.playback.seek_frame(self.events[index].frame_index)
        self.event_cursor = index
        self.events_open = self.resume = False
        self.pressed = self.hover = self.hover_track = None
        return True

    def _handle_events(self, event, layout, key, click, pos):
        if (key in (pg.K_ESCAPE, pg.K_e) or click and
                (layout.done.collidepoint(pos) or not layout.panel.collidepoint(pos))):
            self.events_open = False
            self.hover = self.pressed = None
            if self.resume and self.playback.position_us < self.playback.duration_us:
                self.playback.play()
            return True
        if click and isinstance(self.pressed, tuple):
            return self._choose_event(self.pressed[1])
        if key in (pg.K_RETURN, pg.K_KP_ENTER):
            return self._choose_event(self.event_cursor)
        delta = {pg.K_UP: -1, pg.K_DOWN: 1, pg.K_PAGEUP: -layout.page_size,
                 pg.K_PAGEDOWN: layout.page_size}.get(key, 0)
        if event.type == pg.MOUSEWHEEL:
            delta = -event.y
        if click and self.pressed in ("page_prev", "page_next"):
            delta = layout.page_size if self.pressed == "page_next" else -layout.page_size
        if delta and self.events:
            self.event_cursor = max(0, min(len(self.events) - 1, self.event_cursor + delta))
            return True
        return False

    def _hit(self, pos, layout):
        if self.events is not None and not self.help_open:
            target = self._event_hit(pos, layout)
            if target or self.events_open:
                return target
        return layout.hit(pos, bool(self.selected), self.help_open)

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
        elif name == "mode":
            self.set_mode("fan" if self.mode == "tactical" else "tactical")
        elif name in ("speed", "slower", "faster"):
            index = SPEEDS.index(p.speed)
            if name == "speed":
                index = (index + 1) % len(SPEEDS)
            elif name == "slower":
                index = max(0, index - 1)
            else:
                index = min(len(SPEEDS) - 1, index + 1)
            p.set_speed(SPEEDS[index])

    def _hover(self, pos, layout):
        self.pointer = pos
        element = self._hit(pos, layout)
        track = None
        if (element is None and not self.help_open and not self.events_open and self.pitch
                and layout.bounds.collidepoint(pos) and not self.playback.in_gap):
            track = layout.pick(self.pitch, self.playback.frame, pos, self.playback)
        if track != self.hover_track:
            now = self.clock()
            if track is None:
                self.warm_until = now + TOOLTIP_WARM
            else:
                # First tooltip waits; moving between players shows the next at once.
                warm = self.hover_track is not None or now < self.warm_until
                self.tip_at = now if warm else now + TOOLTIP_DELAY
        # Over the timeline the gap label follows the pointer, so every move redraws.
        changed = (element, track) != (self.hover, self.hover_track) or element == "rail"
        self.hover, self.hover_track = element, track
        return changed

    def refresh_hover(self, layout):
        """Recheck the stationary pointer when markers move or the user seeks."""
        if self.pointer is not None and not self.dragging and not layout.hidden:
            self._hover(self.pointer, layout)

    def _open_guide(self, by_pointer):
        p = self.playback
        self.resume = p.playing
        p.pause()
        self.help_open = True
        self.hover = self.hover_track = None
        # Keyboard actions never animate; a pointer-opened guide materialises briefly.
        self.guide_opened = self.clock() if by_pointer and not self.reduce_motion else None

    def handle(self, event, layout):
        """Return True if the display needs refreshing."""
        p = self.playback
        if event.type == pg.WINDOWFOCUSLOST or (layout.hidden and not self.help_open):
            self.dragging = False
            self.grab = self.pressed = self.hover = self.hover_track = self.pointer = None
            return True
        if event.type == pg.WINDOWLEAVE:
            changed = (self.hover, self.hover_track) != (None, None)
            self.hover = self.hover_track = self.pointer = None
            return changed
        pos = layout.px(event.pos) if hasattr(event, "pos") else None
        key = event.key if event.type == pg.KEYDOWN else None
        click = event.type == pg.MOUSEBUTTONDOWN and event.button == 1
        if pos is not None:
            self.pointer = pos
        if click:
            self.pressed = self._hit(pos, layout)
        if event.type == pg.MOUSEBUTTONUP and event.button == 1 and self.pressed and not self.dragging:
            self.pressed = None
            self._hover(pos, layout)
            return True
        if event.type == pg.MOUSEMOTION and not self.dragging:
            return self._hover(pos, layout)
        if self.events_open:
            return self._handle_events(event, layout, key, click, pos)
        if not self.dragging and not self.help_open and self.events is not None:
            if key == pg.K_e or click and self.pressed == "events":
                self.open_events()
                return True
            if click and isinstance(self.pressed, tuple):
                if self.pressed[0] == "group":
                    first = self.pressed[1][0]
                    self.open_events()
                    self.event_cursor = first
                    return True
                return self._choose_event(self.pressed[1])
        help_keys = (pg.K_h, pg.K_SLASH, pg.K_QUESTION)
        if self.help_open:
            if (key in (pg.K_ESCAPE, *help_keys)
                    or click and (layout.done.collidepoint(pos)
                                  or not layout.panel.collidepoint(pos))):
                self.help_open = False
                self.pressed = None
                self.guide_opened = None
                if self.resume and p.position_us < p.duration_us:
                    p.play()
                return True
            return False
        if not self.dragging and key in help_keys:
            self._open_guide(by_pointer=False)
            return True
        if not self.dragging and click and layout.help_button.collidepoint(pos):
            self._open_guide(by_pointer=True)
            return True
        if not self.dragging:
            if click:
                for mode, rect in layout.modes.items():
                    if rect.collidepoint(pos):
                        self.set_mode(mode)
                        return True
            if key == pg.K_t or (self.selected and click and layout.trail_button.collidepoint(pos)):
                self.trails = not self.trails
                return True
            if self.selected and click and layout.close.collidepoint(pos):
                self.selected = None
                return True
            if click and self.pitch and layout.bounds.collidepoint(pos):
                if not p.in_gap:
                    self.selected = layout.pick(self.pitch, p.frame, pos, p)
                return True
        if event.type == pg.KEYDOWN and not self.dragging:
            keys = {pg.K_SPACE: "play", pg.K_r: "restart", pg.K_l: "labels",
                    pg.K_LEFT: "prev", pg.K_RIGHT: "next", pg.K_MINUS: "slower",
                    pg.K_EQUALS: "faster", pg.K_PLUS: "faster", pg.K_KP_PLUS: "faster",
                    pg.K_KP_MINUS: "slower", pg.K_m: "mode"}
            if event.key in keys:
                self._command(keys[event.key])
                return True
        if click:
            for name, button in layout.buttons.items():
                if button.collidepoint(pos):
                    self._command(name)
                    return True
            if layout.rail.inflate(layout.u(16), 0).collidepoint(pos):
                self.dragging = True
                self.resume = p.playing
                p.pause()
                # Grabbing the knob keeps the moment under the pointer instead of jumping:
                # the drag then moves time by the pointer's travel, not to its position.
                if abs(layout.knob_x(p) - pos[0]) <= layout.u(12):
                    self.grab = (pos[0], p.position_us)
                else:
                    self.grab = None
                    p.seek(layout.seek_time(pos[0], p.duration_us))
                return True
        if self.dragging and (event.type == pg.MOUSEMOTION or
                              (event.type == pg.MOUSEBUTTONUP and event.button == 1)):
            if self.grab is None:
                p.seek(layout.seek_time(pos[0], p.duration_us))
            else:
                start_x, start_us = self.grab
                target = start_us + round((pos[0] - start_x) * p.duration_us / layout.rail.width)
                if pos[0] != start_x and pos[0] <= layout.rail.left:
                    target = 0
                elif pos[0] != start_x and pos[0] >= layout.rail.right:
                    target = p.duration_us
                p.seek(target)
            if event.type == pg.MOUSEBUTTONUP:
                self.dragging = False
                self.pressed = None
                self.grab = None
                self._hover(pos, layout)
                if self.resume and p.position_us < p.duration_us:
                    p.play()
            return True
        return False
