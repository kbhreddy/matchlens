"""Tracking frame rendering. All screen-space decisions stay in the studio.

The static scene (night surround, floodlit pitch, frosted panels) is cached per
window size, density and view mode. Each frame blits it and draws only what
moves. Design values are in points and pass through u() for the display scale.
"""

from math import cos, dist, pi, sin

import pygame as pg

from tracking import idsse
from tracking.models import TrackingFrame, TrackingSequence
from tracking.trails import observation, trail
from .controls import Layout
from .event_view import draw_events, draw_markers, event_backdrop
from .gaps import BALL, Coverage
from .motion import shown
from .restarts import find_restarts, restart_during
from .teams import Kit, kits, label_color, needs_outline, ring_color, sides
from .pitch import GOAL_AREA, GOAL_DEPTH, GOAL_WIDTH, PENALTY_AREA, PENALTY_SPOT, RADIUS, Projection, markings
from .theme import (AMBER, EASE_OUT, FAINT, GRASS, HAIRLINE, INK, LINE, MINT, NIGHT,
                    NIGHT_TOP, PAPER, SECOND, STRIPE, TEAMS, TEXT, blit_disc, blurred, font,
                    glass, glass_layer, pill, pressed, rgba, rounded, set_scale, shadow, ss,
                    switch, tabular, tabular_width, text, u, width)

__all__ = ["Renderer", "font", "INK", "TEAMS", "draw_trail", "draw_guide", "gradient", "field"]

MUTED = "#526876"
RUNOFF = 2.5  # metres of light surround drawn beyond the touchlines


def field(size, pitch):
    """Floodlit pitch on a transparent surface the size of the viewport."""
    k = ss()
    w, h = size
    image = pg.Surface((k * w, k * h), pg.SRCALPHA)
    view = Projection.fit(pitch, (0, 0, *image.get_size()))
    length, mid, scale = pitch.length, pitch.width / 2, view.scale
    left, top = view.project((0, 0))
    play = pg.Rect(round(left), round(top), round(length * scale), round(pitch.width * scale))
    run = play.inflate(2 * RUNOFF * scale, 2 * RUNOFF * scale)
    pg.draw.rect(image, GRASS, run, border_radius=round(1.2 * scale))
    for i in range(0, 12, 2):
        x, y = view.project((length * i / 12, 0))
        pg.draw.rect(image, STRIPE, (round(x), play.top, round(length * scale / 12), play.height))
    stroke = max(2, round(.12 * scale))
    for end, sign in ((0, -1), (length, 1)):
        x, y = view.project((min(end, end + sign * GOAL_DEPTH), mid - GOAL_WIDTH / 2))
        goal = pg.Rect(x, y, GOAL_DEPTH * scale, GOAL_WIDTH * scale)
        pg.draw.rect(image, PAPER, goal)
        pg.draw.rect(image, "#6f8c80", goal, stroke)
    for path in markings(pitch):
        pg.draw.lines(image, LINE, False, [view.project(p) for p in path], stroke)
    pg.draw.circle(image, LINE, view.project((length / 2, mid)), round(scale * RADIUS), stroke)
    for x in (PENALTY_SPOT, length / 2, length - PENALTY_SPOT):
        pg.draw.circle(image, LINE, view.project((x, mid)), max(3, round(.3 * scale)))
    return pg.transform.smoothscale(image, size) if k > 1 else image


def zones(size, pitch):
    """Tactical guide: thirds and five lanes from IFAB box edges. Pure pitch geometry."""
    image = pg.Surface(size, pg.SRCALPHA)
    view = Projection.fit(pitch, (0, 0, *size))
    length, width_m, mid = pitch.length, pitch.width, pitch.width / 2
    colour = rgba(INK, 46)
    dash = max(4, round(view.scale * .9))
    stroke = max(1, u(1))

    def dashed(a, b):
        (x0, y0), (x1, y1) = view.project(a), view.project(b)
        steps = max(1, int(dist((x0, y0), (x1, y1)) // dash))
        for i in range(0, steps, 2):
            t0, t1 = i / steps, min(1, (i + 1) / steps)
            pg.draw.line(image, colour, (x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0),
                         (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1), stroke)

    for x in (length / 3, 2 * length / 3):
        dashed((x, 0), (x, width_m))
    for offset in (GOAL_WIDTH / 2 + GOAL_AREA, GOAL_WIDTH / 2 + PENALTY_AREA):
        for y in (mid - offset, mid + offset):
            dashed((0, y), (length, y))
    return image


def gradient(size, top, bottom):
    # Explicit 24-bit: on macOS the window format carries alpha, and an inherited
    # zero alpha channel would make the whole scene transparent.
    strip = pg.Surface((1, 2), 0, 24)
    strip.set_at((0, 0), top)
    strip.set_at((0, 1), bottom)
    return pg.transform.smoothscale(strip, size)


def _ball_shape(surface, x, y, radius, dead):
    if dead:
        pg.draw.aacircle(surface, "white", (x, y), radius, max(1, u(2)))
        return
    blit_disc(surface, (x, y), radius, "white", ring=INK, ring_width=max(1, u(1)))
    angles = (i * 2 * pi / 5 for i in range(5))
    pg.draw.polygon(surface, INK, [(round(x + radius * .5 * sin(a)),
                                    round(y - radius * .5 * cos(a))) for a in angles])


LIFT_CAP_M = 3.0  # screen lift stops here so lofted balls stay near their ground point


def draw_ball(surface, point, radius, alpha=255, dead=False, height=None, scale=0.0):
    """A dead ball (play stopped, source holds its last position) is drawn as a hollow ring.

    A recorded height above 0.3 m draws a shadow at the ground point and lifts the
    ball towards the viewer: up the screen and slightly larger, capped at three metres.
    """
    x, y = map(round, point)
    if not dead and height is not None and height > .3 and scale > 0:
        lift = min(height, LIFT_CAP_M)
        shadow = pg.Surface((2 * radius + 1, radius + 1), pg.SRCALPHA)
        pg.draw.ellipse(shadow, (0, 0, 0, 70), shadow.get_rect())
        surface.blit(shadow, (x - radius, y - radius // 2))
        y -= round(lift * scale * .6)
        radius = round(radius * (1 + .12 * lift))
    if alpha < 255:
        # Compose on a layer so the panel pattern fades together with the ball.
        pad = radius * 2
        layer = pg.Surface((2 * pad + 1, 2 * pad + 1), pg.SRCALPHA)
        _ball_shape(layer, pad, pad, radius, dead)
        layer.set_alpha(alpha)
        surface.blit(layer, (x - pad, y - pad))
        return
    _ball_shape(surface, x, y, radius, dead)


def draw_trail(screen, points, color):
    """Tapered, fading line through adjacent samples. A dot marks the oldest sample."""
    if len(points) < 2:
        return
    m = u(8)
    box = pg.Rect(min(p[0] for p in points) - m, min(p[1] for p in points) - m, 0, 0)
    box.width = max(p[0] for p in points) + m - box.x
    box.height = max(p[1] for p in points) + m - box.y
    layer = pg.Surface(box.size, pg.SRCALPHA)
    local = [(x - box.x, y - box.y) for x, y in points]
    n = len(local)
    for i in range(1, n):
        t = i / (n - 1)
        shade = rgba(color, round(50 + 190 * t))
        w = u(2) + round(u(3) * t)
        pg.draw.line(layer, shade, local[i - 1], local[i], w)
        pg.draw.circle(layer, shade, local[i], w / 2)
    pg.draw.circle(layer, rgba(color, 140), local[0], u(3.5))
    screen.blit(layer, box)


def silhouette(surface, center, radius, color):
    """Neutral head-and-shoulders placeholder. Never a likeness."""
    k = ss()
    size = 2 * radius
    big = pg.Surface((size * k, size * k), pg.SRCALPHA)
    c = size * k // 2
    base = pg.Color(color)
    pg.draw.circle(big, base.lerp(pg.Color(INK), .45), (c, c), c)
    light = base.lerp(pg.Color("white"), .55)
    pg.draw.circle(big, light, (c, round(c * .78)), round(c * .36))
    pg.draw.ellipse(big, light, (round(c * .38), round(c * 1.25), round(c * 1.24), round(c * 1.1)))
    disc_mask = pg.Surface(big.get_size(), pg.SRCALPHA)
    pg.draw.circle(disc_mask, (255, 255, 255, 255), (c, c), c)
    big.blit(disc_mask, (0, 0), special_flags=pg.BLEND_RGBA_MIN)
    image = pg.transform.smoothscale(big, (size, size)) if k > 1 else big
    surface.blit(image, image.get_rect(center=center))


def hairline(surface, a, b):
    layer = pg.Surface((abs(b[0] - a[0]) or 1, max(1, u(1))), pg.SRCALPHA)
    layer.fill(HAIRLINE)
    surface.blit(layer, a)


def close_glyph(surface, rect, state):
    rect = pressed(rect, state)
    if state != "idle":
        rounded(surface, rect, (255, 255, 255, 40 if state == "hover" else 22), rect.height // 2)
    x, y = rect.center
    r = u(5)
    for d in (-1, 1):
        pg.draw.line(surface, SECOND if state == "idle" else TEXT,
                     (x - r, y - r * d), (x + r, y + r * d), max(1, u(1.5)))


def segments_width(parts):
    return sum(gap + tabular_width(value, size) for value, size, _, gap in parts)


def draw_segments(surface, parts, point):
    """Draw a row of (value, size, colour, gap) runs with tabular digits from point."""
    x, y = point
    for value, size, color, gap in parts:
        x = tabular(surface, value, (x + gap, y), size, color).right


def clock(us, tenths=False):
    unit = 100_000 if tenths else 1_000
    minutes, rest = divmod(((us + unit // 2) // unit) * unit, 60_000_000)
    if tenths:
        return f"{minutes:02}:{rest / 1e6:04.1f}"
    return f"{minutes:02}:{rest / 1e6:06.3f}"


class Renderer:
    def __init__(self, sequence: TrackingSequence, scale=1.0, colors=None):
        self.bundesliga = sequence.source == idsse.SOURCE and sequence.match_id == idsse.MATCH
        if len(sequence.teams) != 2 or (sequence.source != "synthetic" and not self.bundesliga):
            raise ValueError("Choose the synthetic demo or the verified Bundesliga fixture")
        self.sequence = sequence
        self.profiles = {p.player_id: p for p in sequence.profiles}
        if colors is None:
            colors = {k.team_id: Kit(k.primary, k.secondary) for k in sequence.kits}
        self.kits = kits(sequence.teams, colors)   # team -> Kit(primary, secondary)
        self.sides = sides(sequence)               # period -> (left team, right team)
        self.coverage = Coverage(sequence.frames, active_only=self.bundesliga)  # where tracks and the ball are missing
        self._index_of = {id(f): i for i, f in enumerate(sequence.frames)}
        self.scale = scale       # device pixels per point (2 on Retina)
        self.background = None   # field surface sized to Layout.bounds
        self._scenes = {}
        self._scene_key = None
        self._events_background = None

    # ---- cached scene -------------------------------------------------
    def coverage_for(self, frames):
        """Coverage of the frames on screen (the playback's, or the renderer's own)."""
        if self.coverage.frames is not frames:
            self.coverage = Coverage(frames, active_only=self.bundesliga)
            self._index_of = {id(f): i for i, f in enumerate(frames)}
        return self.coverage

    def restart_for(self, frames, index, events):
        """The restart ending the dead-ball stoppage at index, when it is in the clip."""
        # Keep the keyed objects alive and compare identity, so a new clip or
        # event list can never reuse a stale result through a recycled id().
        cached = getattr(self, "_restarts", None)
        if cached is None or cached[0] is not frames or cached[1] is not events:
            self._restarts = frames, events, find_restarts(frames, events)
        return restart_during(self._restarts[2], index)

    def _draw_restart(self, screen, view, radius, restart, frame, mode):
        """Mark the recorded restart spot during the stoppage that precedes it."""
        x, y = map(round, view.project(restart.spot))
        ring = max(u(7), round(radius * .9))
        layer = pg.Surface((2 * ring + 3, 2 * ring + 3), pg.SRCALPHA)
        c = ring + 1
        for k in range(12):  # dashed ring: the spot is known, nothing has moved there yet
            a = k * 2 * pi / 12
            pg.draw.arc(layer, (255, 255, 255, 220), (1, 1, 2 * ring, 2 * ring), a, a + pi / 12, max(1, u(2)))
        screen.blit(layer, (x - c, y - c))
        label = restart.label
        taker = observation(frame, restart.taker) if restart.taker else None
        profile = self.profiles.get(taker.player_id) if taker else None
        if profile and mode == "tactical":
            label += f"  #{profile.shirt}"
        text(screen, label, (x, y - ring - u(8)), u(12), INK, True, "center")

    def coverage_index(self, frame):
        index = self._index_of.get(id(frame))
        if index is None:
            index = 0
        return index

    def side_of(self, period):
        return self.sides.get(period, tuple(self.sequence.teams))

    def _wash(self, layout, left, right):
        """Each half of the surround takes its team's colours, fading towards the centre."""
        w, h = layout.size
        layer = pg.Surface(layout.size, pg.SRCALPHA)
        for team, flip in ((left, False), (right, True)):
            kit = self.kits[team]
            strip = pg.Surface((3, 1), pg.SRCALPHA)
            strip.set_at((0, 0), rgba(kit.primary, 92))
            strip.set_at((1, 0), rgba(kit.secondary, 38))
            strip.set_at((2, 0), rgba(kit.secondary, 0))
            half = pg.transform.smoothscale(strip, (w // 2 + 1, h))
            if flip:
                half = pg.transform.flip(half, True, False)
            layer.blit(half, (w - half.get_width() if flip else 0, 0))
            # A thin band of club colours along the top edge of each side.
            band = pg.Rect(w // 2 if flip else 0, 0, w - w // 2, max(2, u(3)))
            layer.fill(rgba(kit.primary, 230), band)
            accent = pg.Rect(band.x, band.bottom, band.width, max(1, u(1)))
            layer.fill(rgba(kit.secondary, 200), accent)
        return layer

    def _scene(self, layout, mode, side=None):
        side = side or self.side_of(self.sequence.frames[0].period)
        key = (layout.size, layout.scale)
        if self._scene_key != key or self.background is None or \
                self.background.get_size() != layout.bounds.size:
            self._scenes.clear()
            self._scene_key = key
            self.background = field(layout.bounds.size, self.sequence.pitch)
        if (mode, side) in self._scenes:
            return self._scenes[mode, side]
        w, h = layout.size
        scene = gradient(layout.size, NIGHT_TOP, NIGHT)
        view, _ = layout.projection(self.sequence.pitch)
        pitch = self.sequence.pitch
        x0, y0 = view.project((0, 0))
        play = pg.Rect(round(x0), round(y0), round(pitch.length * view.scale),
                       round(pitch.width * view.scale))
        # Floodlight halo: the pitch is the light source of the whole window.
        f = 4 * max(1, round(layout.scale))
        glow = pg.Surface((max(1, w // f), max(1, h // f)), pg.SRCALPHA)
        halo = pg.Rect(play.x // f, play.y // f, play.width // f, play.height // f).inflate(12, 12)
        pg.draw.rect(glow, (150, 200, 180, 70), halo, border_radius=8)
        glow = pg.transform.smoothscale(pg.transform.gaussian_blur(glow, 14), layout.size)
        scene.blit(glow, (0, 0))
        scene.blit(self._wash(layout, *side), (0, 0))
        scene.blit(self.background, layout.bounds)
        if mode == "tactical":
            scene.blit(zones(layout.bounds.size, pitch), layout.bounds)
        frost = blurred(scene, f, 8)
        for rect in (layout.card, layout.transport):
            glass(scene, frost, rect, u(14 if layout.compact else 22))
        self._scenes[mode, side] = scene
        return scene

    # ---- frame --------------------------------------------------------
    def draw(self, screen: pg.Surface, frame: TrackingFrame, labels=True, playback=None, controls=None):
        w, h = screen.get_size()
        set_scale(self.scale)
        layout = Layout((w, h), self.scale)
        if layout.hidden:
            screen.fill(NIGHT)
            text(screen, "Enlarge the window to view the pitch", (w // 2, h // 2),
                 u(14), SECOND, anchor="center")
            return
        mode = controls.mode if controls else "tactical"
        side = self.side_of(frame.period)
        screen.blit(self._scene(layout, mode, side), (0, 0))
        bounds = layout.bounds
        pitch = self.sequence.pitch
        view, radius = layout.projection(pitch)
        screen.set_clip(bounds)
        colors = {team: kit.primary for team, kit in self.kits.items()}
        gap = playback is not None and playback.in_gap
        visible = [] if gap else [p for p in frame.players if p.position is not None]
        # Where to draw: recorded samples, blended towards the next one while playing.
        disp = shown(frame, playback)
        self.coverage_for(playback.frames if playback is not None else self.sequence.frames)
        ball = None if gap else frame.ball.position
        ball_point = view.project(disp.ball) if ball is not None and disp.ball is not None else None
        selected = controls.selected if controls else None
        hover = controls.hover_track if controls else None
        if selected and not gap:
            player = observation(frame, selected)
            if player and player.position is not None:
                if controls.trails and playback is not None:
                    path = list(trail(playback.frames, playback.index, selected))
                    if path and disp.fraction > 0:
                        path.append(disp.players[selected])  # join the trail to the marker
                    draw_trail(screen, [view.project(pt) for pt in path],
                               colors.get(player.team_id, MUTED))
        # The selected and hovered players always draw on top of their neighbours.
        visible.sort(key=lambda item: (item.track_id == selected, item.track_id == hover))
        ring = max(1, round(radius / 7))
        label_min = u(10)
        for player in visible:
            point = view.project(disp.players[player.track_id])
            if not bounds.inflate(2 * radius, 2 * radius).collidepoint(point):
                continue
            x, y = round(point[0]), round(point[1])
            alpha = round(255 * self.coverage.opacity(player.track_id, playback)) if playback else 255
            if alpha <= 0:
                continue
            if player.track_id == selected:
                pg.draw.aacircle(screen, PAPER, (x, y), radius + u(6), u(4))
                pg.draw.aacircle(screen, INK, (x, y), radius + u(6), u(2))
            elif player.track_id == hover:
                pg.draw.aacircle(screen, (255, 255, 255), (x, y), radius + u(5), u(2))
            profile = self.profiles.get(player.player_id)
            label = profile.shirt if profile else player.track_id
            if not labels or radius < label_min:
                label = ""
            if label and ball_point and dist(point, ball_point) < radius * 1.65:
                text(screen, label, (x, y - radius - u(10)), max(u(10), radius - u(2)),
                     INK, True, "center", alpha)
                label = ""
            kit = self.kits.get(player.team_id)
            fill = kit.primary if kit else MUTED
            blit_disc(screen, (x, y), radius, fill, alpha, ring=ring_color(kit) if kit else PAPER,
                      ring_width=ring, outline=INK if needs_outline(fill) else None)
            if label:
                text(screen, label, (x, y), max(u(9), radius - u(4)), label_color(fill), True,
                     "center", alpha)
        if ball_point and bounds.collidepoint(ball_point):
            alpha = round(255 * self.coverage.opacity(BALL, playback)) if playback else 255
            if alpha > 0:
                draw_ball(screen, ball_point, max(u(4), round(radius * .55)), alpha,
                          dead=frame.ball.alive is False, height=disp.ball_height, scale=view.scale)
        if frame.ball.alive is False and playback is not None and not gap:
            restart = self.restart_for(playback.frames, playback.index,
                                       controls.events if controls else None)
            if restart is not None:
                self._draw_restart(screen, view, radius, restart, frame, mode)
        if hover and hover != selected and not gap and controls.tooltip_visible():
            self._tooltip(screen, layout, view, radius, frame, hover, disp)
        screen.set_clip(None)
        self._notice(screen, layout, view, frame, gap, mode)
        # A selection survives missing samples: no marker is drawn, the card reports it.
        self._header(screen, layout, controls)
        self._card(screen, layout, controls, frame, gap, mode, colors, side)
        self._pending_label = None
        self._transport(screen, layout, playback, controls, frame, gap, visible, ball, mode)
        if self._pending_label:
            self._gap_label(screen, layout, *self._pending_label)
        if controls and controls.help_open:
            draw_guide(screen, layout, controls)
        if controls and controls.events_open:
            key = (layout.size, self.scale, id(frame), labels, mode, selected, controls.trails)
            if self._events_background is None or self._events_background[0] != key:
                self._events_background = key, event_backdrop(screen, layout)
            screen.blit(self._events_background[1], (0, 0))
            draw_events(screen, layout, controls, self.profiles, clock)
        else:
            self._events_background = None

    def _notice(self, screen, layout, view, frame, gap, mode):
        """Say plainly what is not tracked right now, in the run-off above the pitch."""
        missing = [p for p in frame.players if p.position is None]
        ball = frame.ball.position is None
        if gap:
            message = "Positions unavailable in this recording gap"
        elif not missing and not ball:
            return
        elif mode == "tactical":
            names = [p.track_id for p in missing] + (["ball"] if ball else [])
            if len(names) > 3:
                message = f"{len(missing)} tracks" + (" and ball" if ball else "") + " not tracked"
            else:
                joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
                message = (joined[0].upper() + joined[1:]) + " not tracked"
        else:
            parts = []
            if ball:
                parts.append("Ball")
            if len(missing) == 1:
                team = missing[0].team_id
                parts.append(f"a {team} player" if team else "a player")
            elif missing:
                parts.append(f"{len(missing)} players")
            joined = " and ".join(parts)
            message = joined[0].upper() + joined[1:] + (" is" if len(parts) == 1 and len(missing) <= 1
                                                         else " are") + " not tracked right now"
        size = u(12 if layout.compact else 13)
        box = pg.Rect(0, 0, width(message, size) + u(34), size + u(14))
        top = view.project((0, 0))[1]
        if layout.compact and top - layout.bounds.top < box.height:
            return  # The dock reports the gap without covering a player.
        box.center = layout.bounds.centerx, round(top - 2 * view.scale)
        box.clamp_ip(layout.bounds)
        rounded(screen, box, rgba(INK, 230), box.height // 2)
        rounded(screen, box, rgba(AMBER, 150), box.height // 2, max(1, u(1)))
        pg.draw.aacircle(screen, AMBER, (box.x + u(14), box.centery), u(4))
        text(screen, message, (box.x + u(24), box.centery), size, "white")

    def _gap_marks(self, screen, layout, playback, bar):
        """Amber marks on the timeline wherever a player or the ball is not tracked.

        Returns [(left, right, run)] in screen pixels, for the hover label.
        """
        rail, duration = layout.rail, playback.duration_us
        if duration <= 0 or not self.coverage.runs:
            return []
        marks = []
        height = bar + u(6)
        cy = rail.centery
        for run in self.coverage.runs:
            start = playback.times[run.start]
            end = start + self.coverage.duration_us(run)
            left = min(rail.right - u(3), rail.left + round(rail.width * start / duration))
            right = max(left + u(3), rail.left + round(rail.width * end / duration))
            right = min(right, rail.right)
            # Ball gaps sit below the bar, player gaps above it, so both stay visible.
            top = cy + u(3) if run.subject == BALL else cy - u(3) - height // 2
            rounded(screen, (left, top, right - left, height // 2), rgba(AMBER, 235), u(1))
            marks.append((left, right, run))
        return marks

    def _gap_label(self, screen, layout, marks, pointer_x, mode):
        near = [run for left, right, run in marks if left - u(6) <= pointer_x <= right + u(6)]
        if not near:
            return
        lines = []
        for run in near[:3]:
            seconds = self.coverage.duration_us(run) / 1e6
            if run.subject == BALL:
                who = "Ball"
            elif mode == "tactical":
                who = run.subject
            else:
                who = f"A {run.team} player" if run.team else "A player"
            lines.append(f"{who} not tracked, {seconds:.1f} s")
        if len(near) > 3:
            lines.append(f"and {len(near) - 3} more")
        size = u(12)
        line_h = size + u(6)
        w = max(width(line, size) for line in lines) + u(24)
        h = line_h * len(lines) + u(12)
        box = pg.Rect(0, 0, w, h)
        if layout.compact:
            # Use the dock's status area so the tooltip never covers player coordinates.
            if len(near) > 1:
                lines = [f"{len(near)} gaps here"]
            elif mode == "fan" and near[0].subject != BALL:
                lines = [f"Player not tracked, {self.coverage.duration_us(near[0]) / 1e6:.1f} s"]
            box.size = u(182), u(22)
            box.midright = layout.rail.right, layout.info_y
        else:
            box.midbottom = pointer_x, layout.rail.centery - u(16)
            box.clamp_ip(screen.get_rect())
        rounded(screen, box, rgba(INK, 255), u(8))
        rounded(screen, box, rgba(AMBER, 140), u(8), max(1, u(1)))
        for k, line in enumerate(lines):
            text(screen, line, (box.x + u(12), box.centery + round((k - (len(lines) - 1) / 2) * line_h)), size, "white")

    def _tooltip(self, screen, layout, view, radius, frame, track, disp):
        player = observation(frame, track)
        if not player or track not in disp.players:
            return
        x, y = view.project(disp.players[track])
        team = player.team_id or "Unknown team"
        profile = self.profiles.get(player.player_id)
        name = f"#{profile.shirt} {profile.name}" if profile else track
        label = f"{name}   {team}"
        size = u(12 if layout.compact else 13)
        box = pg.Rect(0, 0, width(label, size) + u(24), size + u(14))
        box.midbottom = round(x), round(y) - radius - u(8)
        box.clamp_ip(layout.bounds)
        rounded(screen, box, rgba(INK, 225), box.height // 2)
        if player.team_id in self.kits:
            self._team_dot(screen, player.team_id, (box.x + u(12), box.centery), u(5))
        text(screen, label, (box.x + u(20), box.centery), size, "white")

    # ---- chrome -------------------------------------------------------
    def _header(self, screen, layout, controls):
        c, pad, hy = layout.compact, layout.pad, layout.header // 2
        w = layout.size[0]
        pg.draw.aacircle(screen, MINT, (pad + u(9), hy), u(9), u(2))
        pg.draw.aacircle(screen, MINT, (pad + u(9), hy), u(3))
        end = text(screen, "MatchLens", (pad + u(26), hy), u(15 if c else 18), TEXT, True).right
        if not c and w >= u(1000):
            title = "Köln vs Bayern München" if self.bundesliga else "Tactical Studio"
            text(screen, title, (end + u(12), hy), u(15), SECOND)
        hover = controls.hover if controls else None
        press = controls.pressed if controls else None
        mode = controls.mode if controls else "tactical"

        def state(name):
            return "pressed" if press == name else "hover" if hover == name else "idle"

        track = layout.mode_track
        rounded(screen, track, (255, 255, 255, 18), track.height // 2)
        rounded(screen, track, (255, 255, 255, 30), track.height // 2, max(1, u(1)))
        size = u(12 if c else 14)
        for name, rect in layout.modes.items():
            label = name.capitalize()
            active = name == mode
            if active or state(name) != "idle":
                pill(screen, rect, label, size, state(name), active)
            else:
                text(screen, label, rect.center, size, SECOND, anchor="center")
        tag = layout.synthetic
        rounded(screen, tag, rgba(MINT, 26), tag.height // 2)
        rounded(screen, tag, rgba(MINT, 110), tag.height // 2, max(1, u(1)))
        playing = controls and controls.playback.playing
        if self.bundesliga and not playing:
            text(screen, "Bundesliga", tag.center, u(12 if c else 13), MINT, anchor="center")
        elif playing:
            source = "Bundesliga" if self.bundesliga else "Synthetic demo"
            for label, offset in ((source, -6), ("Interpolation on", 6)):
                text(screen, label, (tag.centerx, tag.centery + u(offset)),
                     u(10 if c else 11), MINT, anchor="center")
        else:
            text(screen, "Synthetic demo", tag.center, u(12 if c else 13), MINT, anchor="center")
        pill(screen, layout.help_button, "Controls" if c else "Playback Controls",
             u(13 if c else 14), state("help"))

    def _team_dot(self, screen, team, center, radius):
        kit = self.kits[team]
        pg.draw.aacircle(screen, ring_color(kit), center, radius)
        pg.draw.aacircle(screen, kit.primary, center, max(1, radius - max(1, u(2))))

    def _card(self, screen, layout, controls, frame, gap, mode, colors, side):
        card, c = layout.card, layout.compact
        selected = controls.selected if controls else None
        hover = controls.hover if controls else None
        press = controls.pressed if controls else None

        def state(name):
            return "pressed" if press == name else "hover" if hover == name else "idle"

        teams = side  # legend reads left to right, matching the pitch
        if not selected:
            counts = {t: [0, 0] for t in teams}
            for p in frame.players:
                if p.team_id in counts:
                    counts[p.team_id][1] += 1
                    if p.position is not None and not gap:
                        counts[p.team_id][0] += 1
            if c:
                y = card.centery
                for i, team in enumerate(teams):
                    x = card.left + u(16) if not i else card.right - u(16)
                    sign = 1 if not i else -1
                    self._team_dot(screen, team, (x + sign * u(5), y), u(6))
                    text(screen, team, (x + sign * u(16), y), u(13), TEXT, False,
                         "midleft" if not i else "midright")
                return
            for i, team in enumerate(teams):
                y = card.top + u(30 + 32 * i)
                self._team_dot(screen, team, (card.left + u(27), y), u(7))
                text(screen, team, (card.left + u(44), y), u(17), TEXT)
                seen, total = counts[team]
                value = f"{seen} of {total} tracked" if mode == "tactical" else f"{total} players"
                tabular(screen, value, (card.right - u(20), y), u(13),
                        AMBER if seen < total and mode == "tactical" else SECOND, anchor="midright")
            hairline(screen, (card.left + u(20), card.top + u(92)), (card.right - u(20), card.top + u(92)))
            hint = ("Select a track to inspect its position and trail" if mode == "tactical"
                    else "Click a player to follow their movement")
            text(screen, hint, (card.left + u(20), card.top + u(122)), u(13), SECOND)
            if mode == "tactical" and card.width >= u(420):
                p = self.sequence.pitch
                text(screen, f"{p.length:g} × {p.width:g} m", (card.right - u(20), card.top + u(122)),
                     u(13), FAINT, anchor="midright")
            return

        player = observation(frame, selected)
        team = player.team_id if player and player.team_id else "Unknown team"
        profile = self.profiles.get(selected)
        if profile:
            team = profile.team_id
        tint = colors.get(team, MUTED)
        located = bool(player and player.position is not None and not gap)
        if gap:
            status, status_color = "Recording gap", AMBER
        elif profile and not player:
            status, status_color = "Off pitch", SECOND
        elif not located:
            status, status_color = ("Missing", AMBER) if mode == "tactical" else ("Not tracked now", AMBER)
        elif profile:
            status, status_color = "Tracked", TEXT
        elif mode == "tactical":
            status, status_color = player.status.capitalize(), TEXT
        else:
            status, status_color = "Tracked", TEXT

        # Trail switch and close button share the card's top-right corner.
        tb = layout.trail_button
        if state("trail") == "hover":
            rounded(screen, tb.inflate(u(4), 0), (255, 255, 255, 22), tb.height // 2)
        sw = pg.Rect(0, 0, u(30 if c else 34), u(18 if c else 20))
        sw.midright = tb.right - u(4), tb.centery
        text(screen, "Trail", (tb.left + u(8), tb.centery), u(12 if c else 13), SECOND)
        switch(screen, sw, controls.trails, state("trail"))
        close_glyph(screen, layout.close, state("close"))

        if c:
            y = card.centery
            if player and player.team_id in self.kits:
                self._team_dot(screen, player.team_id, (card.left + u(16), y), u(7))
            else:
                pg.draw.aacircle(screen, tint, (card.left + u(16), y), u(7))
            right = tb.left - u(10)
            screen.set_clip((card.left, card.top, right - card.left, card.height))
            title = f"#{profile.shirt} {profile.short_name}" if profile else selected
            end = text(screen, title, (card.left + u(30), y), u(13), TEXT, True).right
            limit = right if located else right - width(status, u(12)) - u(8)
            if end + u(8) + width(team, u(12)) <= limit:
                end = text(screen, team, (end + u(8), y), u(12), SECOND).right
            if located and mode == "tactical":
                x_m, y_m = player.position
                value = f"X {x_m:.1f}   Y {y_m:.1f} m"
                if end + u(16) + tabular_width(value, u(12)) < right:
                    tabular(screen, value, (right, y), u(12), TEXT, anchor="midright")
            elif not located:
                text(screen, status, (right, y), u(12), AMBER, anchor="midright")
            screen.set_clip(None)
            return

        x, top = card.left, card.top
        silhouette(screen, (x + u(46), top + u(44)), u(26), tint)
        left = x + u(84)
        screen.set_clip((left, top, tb.left - u(10) - left, u(44)))
        title = profile.name if profile else f"Track {selected}"
        room = tb.left - u(10) - left
        if profile and width(title, u(15), True) > room:
            title = profile.short_name
        size = next((u(n) for n in range(19, 11, -1) if width(title, u(n), True) <= room), u(12))
        text(screen, title, (left, top + u(30)), size, TEXT, True)
        screen.set_clip((left, top + u(44), card.right - u(20) - left, u(44)))
        if player and player.team_id in self.kits:
            self._team_dot(screen, player.team_id, (left + u(5), top + u(55)), u(5))
        else:
            pg.draw.aacircle(screen, tint, (left + u(5), top + u(55)), u(4))
        text(screen, team, (left + u(16), top + u(55)), u(14), SECOND)
        identity = (f"Player ID {player.player_id}, name not supplied"
                    if player and player.player_id else "Name and match stats not supplied")
        identity_color = FAINT
        if profile:
            identity = f"{profile.name}  ·  DFL" if title != profile.name else "DFL / IDSSE  ·  2022/23"
        if not located and not gap and (player or not profile):
            # Recorded times only: when this track was last seen and when it returns.
            last, back = self.coverage.last_and_next(selected, self.coverage_index(frame))
            parts = []
            if last is not None:
                parts.append(f"Last tracked {clock(last)}")
            parts.append(f"back at {clock(back)}" if back is not None else "not tracked again in this clip")
            identity = ", ".join(parts)
            identity = identity[0].upper() + identity[1:]
            identity_color = AMBER
        text(screen, identity, (left, top + u(75)), u(12), identity_color)
        screen.set_clip(None)
        hairline(screen, (x + u(20), top + u(96)), (card.right - u(20), top + u(96)))

        facts = [("Shirt", "—", FAINT), ("Position", "—", FAINT)]
        if profile:
            facts = [("Shirt", profile.shirt, TEXT), ("DFL role", profile.position_code or "—", TEXT)]
        if mode == "tactical":
            if located:
                x_m, y_m = player.position
                facts += [("X", f"{x_m:.1f} m", TEXT), ("Y", f"{y_m:.1f} m", TEXT)]
            else:
                facts += [("X", "—", FAINT), ("Y", "—", FAINT)]
        facts.append(("Status", status, status_color))
        col = (card.width - u(40)) / len(facts)
        for i, (label, value, color) in enumerate(facts):
            cx = round(x + u(20) + i * col)
            text(screen, label, (cx, top + u(114)), u(12), FAINT)
            size = u(13) if self.bundesliga and col < u(70) else u(15)
            tabular(screen, value, (cx, top + u(134)), size, color)

    def _transport(self, screen, layout, playback, controls, frame, gap, visible, ball, mode):
        c = layout.compact
        size = u(14 if c else 17)
        small = u(12 if c else 14)
        space = u(10 if c else 16)
        y = layout.info_y
        total = len(frame.players)
        # Coverage on the right is never dropped: it reports missing evidence.
        if gap:
            right = [("Positions unavailable", small, AMBER, 0)]
        elif mode == "tactical":
            right = [(f"{len(visible)}/{total} tracks", small,
                      AMBER if len(visible) != total else SECOND, 0),
                     ("Ball missing" if ball is None else
                      "Ball dead (held)" if frame.ball.alive is False else "Ball present", small,
                      AMBER if ball is None else SECOND, space)]
        else:
            parts = []
            if len(visible) != total:
                parts.append((f"{len(visible)} of {total} players tracked", small, AMBER, 0))
            if ball is None:
                parts.append(("Ball not tracked", small, AMBER, space if parts else 0))
            right = parts or [(f"All {total} players tracked", small, SECOND, 0)]
            if frame.ball.alive is False and ball is not None:
                right.append(("Ball out of play", small, SECOND, space))
        # Time on the left, richest variant that fits beside the coverage.
        if gap:
            variants = [[("Recording gap", size, AMBER, 0)]]
        elif mode == "tactical":
            stamp = (f"P{frame.period}  {clock(frame.timestamp_us)}", size, TEXT, 0)
            frame_no = (f"Frame {frame.frame_id}", small, SECOND, space)
            short = (stamp[0], small, TEXT, 0)
            variants = [[stamp, frame_no], [short, frame_no],
                        [short, (f"#{frame.frame_id}", small, SECOND, space)]]
            if not self.bundesliga and playback is not None and frame.timestamp_us == playback.times[playback.index]:
                variants.insert(0, [stamp, (f" / {clock(playback.duration_us)}", small, FAINT, 0), frame_no])
        else:
            stamp = (clock(frame.timestamp_us, True), size, TEXT, 0)
            variants = [[stamp, (f"Period {frame.period}", small, SECOND, space)], [stamp]]
        reserved = segments_width(right)
        if c and controls and controls.hover == "rail":
            reserved = max(reserved, u(182))
        room = layout.rail.width - reserved - 2 * space
        left = next((v for v in variants if segments_width(v) <= room), variants[-1])
        draw_segments(screen, left, (layout.rail.left, y))
        draw_segments(screen, right, (layout.rail.right - segments_width(right), y))
        if playback is None:
            return

        hover = controls.hover if controls else None
        press = controls.pressed if controls else None
        dragging = controls.dragging if controls else False

        def state(name):
            return "pressed" if press == name else "hover" if hover == name else "idle"

        # Timeline
        rail = layout.rail
        cy = rail.centery
        x = layout.knob_x(playback)
        bar = u(4)
        rounded(screen, (rail.left, cy - bar // 2, rail.width, bar), (255, 255, 255, 46), bar // 2)
        if x > rail.left:
            rounded(screen, (rail.left, cy - bar // 2, x - rail.left, bar), (255, 255, 255, 230), bar // 2)
        marks = self._gap_marks(screen, layout, playback, bar)
        knob = u(9) if dragging or hover == "rail" else u(7)
        blit_disc(screen, (x, cy), knob, "white", ring=None, ring_width=0)
        if hover == "rail" and not dragging and controls.pointer is not None:
            # Drawn after the transport buttons so nothing covers it.
            self._pending_label = (marks, controls.pointer[0], mode)

        # Buttons
        k = u(10) / 10 * (.8 if c else 1)
        for name, rect in layout.buttons.items():
            s = state(name)
            rect = pressed(rect, s)
            bx, by = rect.center
            if name == "play":
                r = rect.width // 2
                fill = {"idle": "#f4f7f5", "hover": "#ffffff", "pressed": "#dde5e1"}[s]
                blit_disc(screen, (bx, by), r, fill, ring=None, ring_width=0)
                if playback.playing:
                    for offset in (-6, 2):
                        pg.draw.rect(screen, INK, (bx + offset * k, by - 8 * k, 4 * k, 16 * k),
                                     border_radius=max(1, u(1)))
                else:
                    pg.draw.polygon(screen, INK, [(bx - 5 * k, by - 9 * k), (bx + 9 * k, by),
                                                  (bx - 5 * k, by + 9 * k)])
            elif name in ("prev", "next"):
                if s != "idle":
                    rounded(screen, rect, (255, 255, 255, 34 if s == "hover" else 18), rect.height // 2)
                d = 1 if name == "next" else -1
                kk = k * (.85 / .8 if c else 1)
                pg.draw.polygon(screen, TEXT, [(bx - d * 6 * kk, by - 7 * kk), (bx + d * 4 * kk, by),
                                               (bx - d * 6 * kk, by + 7 * kk)])
                pg.draw.line(screen, TEXT, (bx + d * 6 * kk, by - 6 * kk), (bx + d * 6 * kk, by + 6 * kk),
                             max(2, round(3 * kk)))
            else:
                label = "Restart" if name == "restart" else f"{playback.speed:g}×"
                pill(screen, layout.buttons[name], label, u(12 if c else 14), s)
        if controls and controls.events is not None:
            draw_markers(screen, layout, controls, self.profiles, clock)


GUIDE = (
    ("Play, pause or replay", ("Space",), "Centre button"),
    ("Step one frame", ("←", "→"), "Step buttons"),
    ("Restart", ("R",), "Restart"),
    ("Seek", (), "Click or drag the timeline"),
    ("Speed 0.25× to 2×", ("−", "+"), "Click the speed"),
    ("Select or clear a player", (), "Click a player, the pitch or ×"),
    ("Movement trail", ("T",), "Trail switch"),
    ("Track IDs", ("L",), ""),
    ("Fan or tactical view", ("M",), "Switch in the header"),
    ("Playback Controls", ("H", "?"), "Playback Controls button"),
    ("Close guide or exit Studio", ("Esc",), "Done or close window"),
)


def keycap(surface, label, point, size):
    w = max(size + u(12), width(label, size) + u(14))
    rect = pg.Rect(0, 0, w, size + u(10))
    rect.midleft = point
    rounded(surface, rect, (255, 255, 255, 26), u(6))
    rounded(surface, rect, (255, 255, 255, 70), u(6), max(1, u(1)))
    text(surface, label, rect.center, size, TEXT, anchor="center")
    return rect.right


def draw_guide(screen, layout, controls=None):
    """Modal guide. Opened by pointer, it materialises (scale and opacity) in 220 ms;
    opened by keyboard it appears at once."""
    t = EASE_OUT(controls.guide_progress()) if controls is not None else 1.0
    f = 4 * max(1, round(layout.scale))
    frost = blurred(screen, f, 10)
    shade = pg.Surface(screen.get_size(), pg.SRCALPHA)
    shade.fill((6, 14, 20, round(120 * t)))
    screen.blit(shade, (0, 0))
    frost.blit(shade, (0, 0))
    panel = layout.panel
    radius = u(22)
    sheet = glass_layer(frost, panel, radius, tint=(24, 44, 58, 200))
    local = pg.Rect(0, 0, *panel.size)
    small = layout.small_panel
    title, size = (u(18), u(12)) if small else (u(22), u(14))
    inset = u(16 if small else 24)
    done = layout.done.move(-panel.x, -panel.y)
    text(sheet, "Playback Controls", (local.x + inset, done.centery), title, TEXT, True)
    state = "idle"
    if controls is not None and controls.hover == "done":
        state = "pressed" if controls.pressed == "done" else "hover"
    pill(sheet, done, "Done", u(13), state, active=True)
    head = done.bottom + u(8 if small else 14)
    if not small:
        text(sheet, "Playback pauses while this guide is open.", (inset, head + u(4)), u(13), SECOND)
        head += u(22)
    guide = GUIDE
    if controls and controls.events is not None:
        guide = GUIDE[:-2] + (("Match events", ("E",), "Events or a diamond"),) + GUIDE[-2:]
    rows = (local.bottom - u(8 if small else 14) - head) / len(guide)
    keys_x = round(local.width * (.44 if small else .42))
    for i, (action, keys, mouse) in enumerate(guide):
        top = head + round(i * rows)
        hairline(sheet, (inset, top), (local.right - inset, top))
        y = top + round(rows / 2)
        text(sheet, action, (inset, y), size, TEXT)
        x = keys_x
        for key in keys:
            x = keycap(sheet, key, (x, y), size - u(2)) + u(6)
        if mouse:
            text(sheet, mouse, (local.right - inset, y), size - (u(1) if small else 0), SECOND,
                 anchor="midright")
    if t < 1:
        # Materialise from 96% with opacity; never from nothing.
        scale = .96 + .04 * t
        sheet = pg.transform.smoothscale(sheet, (round(panel.width * scale), round(panel.height * scale)))
        sheet.set_alpha(round(255 * t))
        screen.blit(sheet, sheet.get_rect(center=panel.center))
        return
    halo, pad = shadow(panel.size, radius, u(24), 140)
    screen.blit(halo, (panel.x - pad, panel.y - pad))
    screen.blit(sheet, panel)
