"""Tracking frame rendering. All screen-space decisions stay in the studio."""

from functools import lru_cache
from math import cos, dist, pi, sin

import pygame as pg

from tracking.models import TrackingFrame, TrackingSequence
from tracking.trails import observation, trail, TRAIL_SECONDS
from .controls import Layout
from .pitch import GOAL_DEPTH, GOAL_WIDTH, PENALTY_SPOT, RADIUS, Projection, markings

INK, PAPER, MUTED = "#142c39", "#f7f8f4", "#526876"
TEAMS = ("#00796e", "#b94720")
GRASS, STRIPE, LINE = "#dceae2", "#e3eee7", "#739b8c"
MINT = "#79e3c6"


@lru_cache(maxsize=24)
def font(size, bold):
    return pg.font.SysFont("arial,helvetica,dejavusans", size, bold=bold)


def text(surface, value, point, size, color=INK, bold=False, anchor="midleft"):
    label = font(size, bold).render(value, True, color)
    surface.blit(label, label.get_rect(**{anchor: point}))


def field(size, pitch):
    """Supersample the static field once per layout to smooth lines and arcs."""
    width, height = size
    image = pg.Surface((2 * width, 2 * height))
    image.fill(GRASS)
    view = Projection.fit(pitch, (0, 0, *image.get_size()))
    length, mid = pitch.length, pitch.width / 2
    scale = view.scale
    for i in range(0, 12, 2):
        x, y = view.project((length * i / 12, 0))
        pg.draw.rect(image, STRIPE, (x, y, length * scale / 12, pitch.width * scale))
    for end, sign in ((0, -1), (length, 1)):
        x, y = view.project((min(end, end + sign * GOAL_DEPTH), mid - GOAL_WIDTH / 2))
        goal = pg.Rect(x, y, GOAL_DEPTH * scale, GOAL_WIDTH * scale)
        pg.draw.rect(image, PAPER, goal)
        pg.draw.rect(image, MUTED, goal, 3)
    for path in markings(pitch):
        pg.draw.lines(image, LINE, False, [view.project(p) for p in path], 3)
    pg.draw.circle(image, LINE, view.project((length / 2, mid)), round(scale * RADIUS), 3)
    for x in (PENALTY_SPOT, length / 2, length - PENALTY_SPOT):
        pg.draw.circle(image, LINE, view.project((x, mid)), 5)
    return pg.transform.smoothscale(image, size)


def marker(surface, point, radius, color, label=""):
    # Anti-aliased outline keeps neighbouring markers distinguishable on the stripes.
    x, y = map(round, point)
    for r, shade in ((radius + 2, PAPER), (radius, color)):
        pg.draw.aacircle(surface, shade, (x, y), r)
    if label:
        text(surface, label, (x, y), radius, "white", True, "center")


def draw_ball(surface, point, radius):
    x, y = map(round, point)
    pg.draw.aacircle(surface, INK, (x, y), radius + 2)
    pg.draw.aacircle(surface, "white", (x, y), radius)
    angles = (i * 2 * pi / 5 for i in range(5))
    pg.draw.polygon(surface, INK, [(round(x + radius * .55 * sin(a)),
                                    round(y - radius * .55 * cos(a))) for a in angles])


class Renderer:
    def __init__(self, sequence: TrackingSequence):
        if sequence.source != "synthetic" or len(sequence.teams) != 2:
            raise ValueError("Studio currently supports only two-team synthetic demos")
        self.sequence = sequence
        self.background = None

    def draw(self, screen: pg.Surface, frame: TrackingFrame, labels=True, playback=None, controls=None):
        w, h = screen.get_size()
        screen.fill(PAPER)
        layout = Layout((w, h))
        compact = layout.compact
        if layout.hidden:
            text(screen, "Enlarge the window to view the pitch", (w // 2, h // 2),
                 14, anchor="center")
            return
        footer = layout.height if playback is not None else (42 if compact else 60)
        if playback is None:
            layout.bounds.height += layout.height - footer
        bounds = layout.bounds
        pitch = self.sequence.pitch
        view, radius = layout.projection(pitch)
        if self.background is None or self.background.get_size() != bounds.size:
            self.background = field(bounds.size, pitch)
        screen.blit(self.background, bounds)
        screen.set_clip(bounds)
        colors = dict(zip(self.sequence.teams, TEAMS))
        gap = playback is not None and playback.in_gap
        visible = [] if gap else [p for p in frame.players if p.position is not None]
        ball = None if gap else frame.ball.position
        ball_point = view.project(ball) if ball is not None else None
        selected = controls.selected if controls else None
        if selected and not gap:
            player = observation(frame, selected)
            if player and player.position is not None:
                if controls.trails:
                    path = trail(playback.frames, playback.index, selected)
                    draw_trail(screen, [view.project(pt) for pt in path],
                               colors.get(player.team_id, MUTED))
                point = view.project(player.position)
                pg.draw.aacircle(screen, PAPER, point, radius + 7, 5)
                pg.draw.aacircle(screen, INK, point, radius + 6, 2)
                visible.sort(key=lambda item: item.track_id == selected)
        for player in visible:
            point = view.project(player.position)
            if bounds.inflate(2 * radius, 2 * radius).collidepoint(point):
                label = player.track_id if labels and radius >= 10 else ""
                if label and ball_point and dist(point, ball_point) < radius * 1.65:
                    text(screen, label, (round(point[0]), round(point[1]) - radius - 10),
                         radius, INK, True, "center")
                    label = ""
                marker(screen, point, radius, colors.get(player.team_id, MUTED), label)
        if ball_point and bounds.collidepoint(ball_point):
            draw_ball(screen, ball_point, max(4, round(radius * .55)))
        screen.set_clip(None)
        self._chrome(screen, layout, controls, frame, gap)
        if playback is not None:
            transport(screen, layout, playback)
        y = h - footer // 2 if playback is None else (h - 52 if compact else layout.y)
        size = 14 if compact else 16
        minutes, us = divmod(frame.timestamp_us, 60_000_000)
        stamp = f"P{frame.period}   {minutes:02}:{us / 1e6:06.3f}    Frame {frame.frame_id}"
        text(screen, "Recording gap" if gap else stamp, (layout.pad, y), size, bold=True)
        status = f"{len(visible)}/{len(frame.players)} tracks    Ball " + (
            "missing" if ball is None else "present")
        missing = len(visible) != len(frame.players) or ball is None
        text(screen, "Positions unavailable" if gap else status, (w - layout.pad, y),
             size, TEAMS[1] if missing else MUTED, missing, "midright")


        if controls and controls.help_open:
            draw_guide(screen, layout)

    def _chrome(self, screen, layout, controls, frame, gap):
        header, legend, compact = layout.header, layout.legend, layout.compact
        w, h = screen.get_size()
        pad, size = (16, 14) if compact else (30, 17)
        y = header // 2
        pg.draw.rect(screen, INK, (0, 0, w, header))
        pg.draw.aacircle(screen, MINT, (pad + 10, y), 10, 2)
        pg.draw.aacircle(screen, MINT, (pad + 10, y), 4)
        text(screen, "MATCHLENS", (pad + 32, y), size, "white", True)
        if w >= 700:
            text(screen, "Tactical Studio", (pad + 164, y), size, PAPER)
        button = layout.help_button
        text(screen, "SYNTHETIC DEMO", (button.left - 18, y), size - 2, MINT, True, "midright")
        pg.draw.rect(screen, "#2a4855", button, border_radius=16)
        pg.draw.rect(screen, "#54717b", button, 1, border_radius=16)
        text(screen, "Controls" if compact else "Playback Controls", button.center,
             13 if compact else 15, PAPER, True, "center")
        if controls and controls.selected:
            draw_details(screen, layout, controls, frame, gap)
            return
        y = header + legend // 2
        for i, team in enumerate(self.sequence.teams):
            x = pad if not i else w - pad
            sign = 1 if not i else -1
            pg.draw.aacircle(screen, TEAMS[i], (x + sign * 7, y), 7)
            text(screen, team, (x + sign * 24, y), size, INK, True,
                 "midright" if i else "midleft")
        if not compact:
            pitch = self.sequence.pitch
            text(screen, f"{pitch.length:g} × {pitch.width:g} m", (w // 2, y),
                 15, MUTED, anchor="center")


def transport(screen, layout, playback):
    """Time-proportional rail and transport buttons using the input hitboxes."""
    rail = layout.rail
    y = rail.centery
    fraction = playback.position_us / max(1, playback.duration_us)
    x = rail.left + round(rail.width * fraction)
    pg.draw.line(screen, "#cadbd4", (rail.left, y), (rail.right, y), 4)
    pg.draw.line(screen, TEAMS[0], (rail.left, y), (x, y), 4)
    pg.draw.aacircle(screen, TEAMS[0], (x, y), 7)
    pg.draw.aacircle(screen, PAPER, (x, y), 3)
    for name, rect in layout.buttons.items():
        x, y = rect.center
        if name == "play":
            pg.draw.aacircle(screen, TEAMS[0], (x, y), 19 if layout.compact else 22)
            if playback.playing:
                for offset in (-6, 2):
                    pg.draw.rect(screen, PAPER, (x + offset, y - 8, 4, 16), border_radius=1)
            else:
                pg.draw.polygon(screen, PAPER, [(x - 5, y - 9), (x + 9, y), (x - 5, y + 9)])
        elif name in ("prev", "next"):
            d = 1 if name == "next" else -1
            pg.draw.polygon(screen, INK, [(x - d*6, y - 7), (x + d*4, y), (x - d*6, y + 7)])
            pg.draw.line(screen, INK, (x + d*6, y - 6), (x + d*6, y + 6), 3)
        else:
            pg.draw.rect(screen, "#e4ede8", rect.inflate(0, -6), border_radius=16)
            label = "Restart" if name == "restart" else f"{playback.speed:g}×"
            text(screen, label, rect.center, 14, INK, True, "center")


def draw_trail(screen, points, color):
    """A fading line connects adjacent samples. A dot marks the oldest sample."""
    if len(points) < 2:
        return
    start = pg.Color(GRASS)
    for i in range(1, len(points)):
        shade = start.lerp(pg.Color(color), .25 + .75 * i / len(points))
        pg.draw.line(screen, shade, points[i-1], points[i], 4)
    pg.draw.aacircle(screen, color, points[0], 3)


def draw_details(screen, layout, controls, frame, gap):
    player = observation(frame, controls.selected)
    y = layout.close.centery
    compact = layout.compact
    size = 12 if compact else 16
    identity = controls.selected
    if player and player.player_id is not None:
        identity += f"  /  {player.player_id}"
    team = player.team_id if player and player.team_id else "Unknown team"
    location = "Position unavailable"
    if player and player.position is not None and not gap:
        x, dy = player.position
        location = f"X {x:.1f} m    Y {dy:.1f} m"
    if compact:
        detail = f"{identity}   {team}"
    else:
        detail = f"Track {identity}     /     {team}"
        if player and player.position is not None and not gap:
            location = f"{player.status.capitalize()}     /     {location}"
    right = layout.trail_button.left - (14 if compact else 36)
    available = right - layout.pad - font(size, False).size(location)[0] - 10
    screen.set_clip((layout.pad, layout.header, available, layout.legend))
    text(screen, detail, (layout.pad, y), size, INK, True)
    screen.set_clip(None)
    text(screen, location, (right, y), size, MUTED, anchor="midright")
    pg.draw.rect(screen, "#d8ede5" if controls.trails else "#e4e8e7",
                 layout.trail_button, border_radius=14)
    value = f"{TRAIL_SECONDS}s" if controls.trails else "off"
    text(screen, f"Trail  {value}", layout.trail_button.center, size, INK, True, "center")
    text(screen, "×", layout.close.center, 22, MUTED, True, "center")


GUIDE = (
    ("Play / pause / replay", "Space  or  centre button"),
    ("Previous / next frame", "Left / Right  or  step buttons"),
    ("Restart", "R  or  Restart"),
    ("Seek", "Click or drag the timeline"),
    ("Speed  0.25× to 2×", "− / +  or  click the speed"),
    ("Select / clear", "Click a player / empty pitch"),
    ("Movement trail", "T  or  Trail"),
    ("Track IDs", "L"),
    ("Playback Controls", "H  or  ?"),
    ("Close guide / exit Studio", "Esc"),
)


def draw_guide(screen, layout):
    shade = pg.Surface(screen.get_size(), pg.SRCALPHA)
    shade.fill((9, 29, 39, 135))
    screen.blit(shade, (0, 0))
    panel = layout.panel
    pg.draw.rect(screen, PAPER, panel, border_radius=20)
    pg.draw.rect(screen, "white", panel, 2, border_radius=20)
    small = panel.width < 530 or panel.height < 400
    text(screen, "Playback Controls", (panel.x + 20, panel.y + 25), 19 if small else 22, INK, True)
    pg.draw.rect(screen, TEAMS[0], layout.done, border_radius=15)
    text(screen, "Done", layout.done.center, 14, PAPER, True, "center")
    height = (panel.height - 62) / len(GUIDE)
    size = 13 if small else 16
    for i, (action, shortcut) in enumerate(GUIDE):
        top = panel.top + 51 + round(i * height)
        pg.draw.line(screen, "#dce5e0", (panel.x + 20, top), (panel.right - 20, top))
        y = top + round(height / 2)
        text(screen, action, (panel.x + 20, y), size, INK, True)
        text(screen, shortcut, (panel.right - 20, y), size, MUTED, anchor="midright")
