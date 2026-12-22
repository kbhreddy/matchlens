"""Floodlit glass: palette, type, motion curves and cached surfaces for the Studio.

Everything expensive (blur, shadows, supersampled corners) is built once per
size and reused. Per-frame drawing only blits finished surfaces.

Units: drawing helpers take device pixels. Design values are written in points
and converted with u(), which follows the display's pixel density (2 on Retina).
"""

from functools import lru_cache

import pygame as pg

# Night surround and glass
NIGHT, NIGHT_TOP = "#0f1c25", "#17293a"
GLASS_TINT = (28, 51, 66, 150)
GLASS_EDGE = (255, 255, 255, 28)
GLASS_SHEEN = (255, 255, 255, 46)

# Text on glass. Faint text stays above 4.5:1 on the glass tint.
TEXT, SECOND, FAINT = "#eef3f1", "#a3b7c1", "#7d939f"
HAIRLINE = (255, 255, 255, 22)

# Pitch and teams (navy, teal and burnt orange kept for recognition)
INK, PAPER = "#142c39", "#f7f8f4"
TEAMS = ("#00796e", "#b94720")
GRASS, STRIPE, LINE = "#dde9e1", "#e5efe8", "#8aae9f"
MINT = "#79e3c6"
AMBER = "#e8a848"

FONT_FALLBACK = "helveticaneue,helvetica,arial,dejavusans"

# Press feedback: pressed controls shrink to this fraction of their size.
PRESS_SCALE = .97

_scale = 1.0


def set_scale(scale):
    global _scale
    _scale = scale


def u(value):
    """Design points to device pixels at the current density."""
    return round(value * _scale)


def ss():
    """Supersampling factor: high-density displays already have the pixels."""
    return 1 if _scale >= 2 else 2


# ---- motion -----------------------------------------------------------

def cubic_bezier(x1, y1, x2, y2):
    """CSS-style timing function: returns f(t) for t in [0, 1]."""
    def sample(a, b, t):
        return ((1 - 3 * b + 3 * a) * t + (3 * b - 6 * a)) * t * t + 3 * a * t

    def solve(x):
        t = x
        for _ in range(8):
            err = sample(x1, x2, t) - x
            slope = (3 * (1 - 3 * x2 + 3 * x1) * t + 2 * (3 * x2 - 6 * x1)) * t + 3 * x1
            if abs(err) < 1e-5 or slope == 0:
                break
            t -= err / slope
        return sample(y1, y2, min(1, max(0, t)))

    return lambda t: 0.0 if t <= 0 else 1.0 if t >= 1 else solve(t)


# Strong ease-out for UI entrances: starts fast, settles gently.
EASE_OUT = cubic_bezier(0.23, 1, 0.32, 1)


# ---- type -------------------------------------------------------------

@lru_cache(maxsize=64)
def font(size, bold=False):
    path = pg.font.match_font("sfns")
    if path:
        face = pg.font.Font(path, size)
        face.bold = bold
        return face
    return pg.font.SysFont(FONT_FALLBACK, size, bold=bold)


def text(surface, value, point, size, color=TEXT, bold=False, anchor="midleft", alpha=255):
    label = font(size, bold).render(value, True, color)
    if alpha < 255:
        label.set_alpha(alpha)
    rect = label.get_rect(**{anchor: point})
    surface.blit(label, rect)
    return rect


def width(value, size, bold=False):
    return font(size, bold).size(value)[0]


@lru_cache(maxsize=1024)
def _glyph(char, size, color, bold):
    return font(size, bold).render(char, True, color)


@lru_cache(maxsize=64)
def _digit_advance(size, bold):
    return max(font(size, bold).size(d)[0] for d in "0123456789")


def tabular_width(value, size, bold=False):
    advance = _digit_advance(size, bold)
    return sum(advance if c.isdigit() else font(size, bold).size(c)[0] for c in value)


def tabular(surface, value, point, size, color=TEXT, bold=False, anchor="midleft"):
    """Draw digits in equal cells so running clocks and coordinates never shift."""
    advance = _digit_advance(size, bold)
    total = tabular_width(value, size, bold)
    rect = pg.Rect(0, 0, total, font(size, bold).get_height())
    setattr(rect, anchor, point)
    x = rect.x
    for c in value:
        glyph = _glyph(c, size, color, bold)
        cell = advance if c.isdigit() else glyph.get_width()
        surface.blit(glyph, (x + (cell - glyph.get_width()) // 2, rect.y))
        x += cell
    return rect


# ---- shapes -----------------------------------------------------------

def rgba(color, alpha=255):
    c = pg.Color(color)
    return c.r, c.g, c.b, alpha


@lru_cache(maxsize=96)
def mask(size, radius):
    """White rounded rectangle with anti-aliased corners, alpha carries the shape."""
    k = ss()
    w, h = size
    big = pg.Surface((w * k, h * k), pg.SRCALPHA)
    pg.draw.rect(big, (255, 255, 255, 255), big.get_rect(), border_radius=radius * k)
    return pg.transform.smoothscale(big, size) if k > 1 else big


def rounded(surface, rect, color, radius, border=0):
    """Smooth rounded rectangle (fill or outline) with alpha."""
    rect = pg.Rect(rect)
    if rect.width <= 0 or rect.height <= 0:
        return
    layer = _rounded(rect.size, tuple(rgba(color) if isinstance(color, str) else color),
                     radius, border, ss())
    surface.blit(layer, rect)


@lru_cache(maxsize=512)
def _rounded(size, color, radius, border, k):
    w, h = size
    big = pg.Surface((w * k, h * k), pg.SRCALPHA)
    pg.draw.rect(big, color, big.get_rect(), border * k, border_radius=radius * k)
    return pg.transform.smoothscale(big, size) if k > 1 else big


def pressed(rect, state):
    """Pressed controls shrink about their centre, confirming the press instantly."""
    rect = pg.Rect(rect)
    if state != "pressed":
        return rect
    shrunk = pg.Rect(0, 0, round(rect.width * PRESS_SCALE), round(rect.height * PRESS_SCALE))
    shrunk.center = rect.center
    return shrunk


def blurred(surface, factor=4, radius=6):
    """Cheap frosted copy: downscale, blur, upscale."""
    w, h = surface.get_size()
    small = pg.transform.smoothscale(surface, (max(1, w // factor), max(1, h // factor)))
    small = pg.transform.gaussian_blur(small, radius)
    return pg.transform.smoothscale(small, (w, h))


def shadow(size, radius, spread, alpha=110):
    w, h = size
    pad = spread * 2
    layer = pg.Surface((w + 2 * pad, h + 2 * pad), pg.SRCALPHA)
    pg.draw.rect(layer, (2, 8, 14, alpha), (pad, pad + spread // 3, w, h), border_radius=radius)
    return pg.transform.gaussian_blur(layer, max(1, spread // 2)), pad


def glass_layer(frost, rect, radius, tint=GLASS_TINT):
    """One glass panel as a standalone surface: frost, tint, sheen and edges."""
    rect = pg.Rect(rect)
    panel = pg.Surface(rect.size, pg.SRCALPHA)
    panel.blit(frost, (0, 0), rect)
    tinted = pg.Surface(rect.size, pg.SRCALPHA)
    tinted.fill(tint)
    panel.blit(tinted, (0, 0))
    # Specular sheen: light catching the upper edge of the material.
    band = u(24)
    sheen = pg.Surface((1, band), pg.SRCALPHA)
    for y in range(band):
        sheen.set_at((0, y), (255, 255, 255, round(18 * (1 - y / band) ** 2)))
    panel.blit(pg.transform.scale(sheen, (rect.width, band)), (0, 0))
    panel.blit(mask(rect.size, radius), (0, 0), special_flags=pg.BLEND_RGBA_MIN)
    rounded(panel, panel.get_rect(), GLASS_EDGE, radius, max(1, u(1)))
    top = pg.Surface((max(1, rect.width - 2 * radius), max(1, u(1))), pg.SRCALPHA)
    top.fill(GLASS_SHEEN)
    panel.blit(top, (radius, 0))
    return panel


def glass(target, frost, rect, radius, tint=GLASS_TINT, raised=True):
    """Composite one glass panel onto target using a blurred copy of what lies beneath."""
    rect = pg.Rect(rect).clip(target.get_rect())
    if rect.width <= 0 or rect.height <= 0:
        return
    radius = min(radius, rect.width // 2, rect.height // 2)
    if raised:
        layer, pad = shadow(rect.size, radius, u(18))
        target.blit(layer, (rect.x - pad, rect.y - pad))
    target.blit(glass_layer(frost, rect, radius, tint), rect)


def pill(surface, rect, label, size, state="idle", active=False, color=TEXT):
    """Small interactive capsule. state is idle, hover or pressed."""
    rect = pressed(rect, state)
    fill = {"idle": 20, "hover": 38, "pressed": 14}[state]
    if active:
        rounded(surface, rect, (255, 255, 255, 214 if state == "pressed" else 232), rect.height // 2)
        color = INK
    else:
        rounded(surface, rect, (255, 255, 255, fill), rect.height // 2)
        rounded(surface, rect, (255, 255, 255, 34 if state == "idle" else 60),
                rect.height // 2, max(1, u(1)))
    text(surface, label, rect.center, size, color, False, "center")


def switch(surface, rect, on, state="idle"):
    """iOS-style toggle. rect is the track."""
    rect = pressed(rect, state)
    track = rgba(MINT, 235) if on else (255, 255, 255, 46 if state == "idle" else 70)
    rounded(surface, rect, track, rect.height // 2)
    r = rect.height // 2 - u(2)
    x = rect.right - r - u(2) if on else rect.left + r + u(2)
    pg.draw.aacircle(surface, (0, 0, 0), (x, rect.centery + u(1)), r)
    pg.draw.aacircle(surface, "white", (x, rect.centery), r)


@lru_cache(maxsize=128)
def disc(radius, color, ring="white", ring_width=2, shade=True, k=2, outline=None):
    """Supersampled marker sprite with ring, optional outline and soft contact shadow.

    The centre stays the exact fill colour so tests and colour pickers see the team.
    """
    pad = max(4, radius // 2)
    edge = max(1, ring_width // 2) if outline else 0
    size = 2 * (radius + ring_width + edge + pad) + 1
    big = pg.Surface((size * k, size * k), pg.SRCALPHA)
    c = size * k // 2
    if shade:
        blob = pg.Surface((size * k, size * k), pg.SRCALPHA)
        offset = max(1, radius // 6) * k
        pg.draw.circle(blob, (4, 18, 26, 90), (c, c + offset), (radius + ring_width) * k)
        big.blit(pg.transform.gaussian_blur(blob, max(1, radius // 5) * k), (0, 0))
    if outline:
        pg.draw.circle(big, outline, (c, c), (radius + ring_width + edge) * k)
    if ring:
        pg.draw.circle(big, ring, (c, c), (radius + ring_width) * k)
    pg.draw.circle(big, color, (c, c), radius * k)
    sprite = pg.transform.smoothscale(big, (size, size)) if k > 1 else big
    # Restore an exact solid core after resampling.
    pg.draw.circle(sprite, color, (size // 2, size // 2), max(1, radius - 2))
    return sprite


def blit_disc(surface, point, radius, color, alpha=255, **style):
    sprite = disc(radius, color, k=ss(), **style)
    if alpha < 255:
        sprite = sprite.copy()
        sprite.set_alpha(alpha)
    x, y = map(round, point)
    surface.blit(sprite, sprite.get_rect(center=(x, y)))


def clear_caches():
    for cached in (font, _glyph, _digit_advance, mask, _rounded, disc):
        cached.cache_clear()
