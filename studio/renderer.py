"""Static frame rendering. All screen-space decisions stay in the studio."""

from functools import lru_cache
from math import cos, pi, sin

import pygame as pg

from tracking.models import TrackingFrame, TrackingSequence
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

    def draw(self, screen: pg.Surface, frame: TrackingFrame, labels=True):
        w, h = screen.get_size()
        screen.fill(PAPER)
        compact = w < 840 or h < 620
        if w < 480 or h < 350:
            text(screen, "Enlarge the window to view the pitch", (w // 2, h // 2),
                 14, anchor="center")
            return
        header, legend, footer = (42, 38, 42) if compact else (60, 54, 60)
        top = header + legend
        bounds = pg.Rect(0, top, w, h - top - footer)
        pitch = self.sequence.pitch
        view = Projection.fit(pitch, tuple(bounds))
        if self.background is None or self.background.get_size() != bounds.size:
            self.background = field(bounds.size, pitch)
        screen.blit(self.background, bounds)
        radius = max(4, min(18, round(view.scale * 1.35)))
        screen.set_clip(bounds)
        colors = dict(zip(self.sequence.teams, TEAMS))
        visible = [p for p in frame.players if p.position is not None]
        for player in visible:
            point = view.project(player.position)
            if bounds.inflate(2 * radius, 2 * radius).collidepoint(point):
                label = player.track_id if labels and radius >= 10 else ""
                marker(screen, point, radius, colors.get(player.team_id, MUTED), label)
        ball = frame.ball.position
        if ball is not None and bounds.collidepoint(view.project(ball)):
            draw_ball(screen, view.project(ball), max(4, round(radius * .55)))
        screen.set_clip(None)
        self._chrome(screen, frame, header, legend, footer, compact, len(visible), labels if radius >= 10 else None)

    def _chrome(self, screen, frame, header, legend, footer, compact, count, labels):
        w, h = screen.get_size()
        pad, size = (16, 14) if compact else (30, 17)
        y = header // 2
        pg.draw.rect(screen, INK, (0, 0, w, header))
        pg.draw.aacircle(screen, MINT, (pad + 10, y), 10, 2)
        pg.draw.aacircle(screen, MINT, (pad + 10, y), 4)
        text(screen, "MATCHLENS", (pad + 32, y), size, "white", True)
        text(screen, "Tactical Studio", (pad + (140 if compact else 164), y), size, MINT)
        text(screen, "SYNTHETIC DEMO", (w - pad, y), size - 2, MINT, True, "midright")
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
        y = h - footer // 2
        minutes, us = divmod(frame.timestamp_us, 60_000_000)
        text(screen, f"P{frame.period}   {minutes:02}:{us / 1e6:06.3f}    Frame {frame.frame_id}",
             (pad, y), size, bold=True)
        missing = count != len(frame.players) or frame.ball.position is None
        status = f"{count}/{len(frame.players)} tracks    Ball " + (
            "missing" if frame.ball.position is None else "present")
        text(screen, status, (w - pad, y), size, TEAMS[1] if missing else MUTED,
             missing, "midright")
        if not compact:
            hint = "L   Hide IDs" if labels else "L   Show IDs"
            if labels is None:
                hint = "Enlarge for IDs"
            text(screen, hint + "       Esc   Close", (w // 2, y), 14, MUTED, anchor="center")
