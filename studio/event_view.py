"""Clip event list and timeline, in the existing Liquid Glass theme."""

import pygame as pg

from .theme import (AMBER, FAINT, INK, MINT, SECOND, TEXT, blurred, glass, pill,
                    rgba, rounded, tabular, text, u, width)


def _fit(value, limit, size, bold=False):
    if width(value, size, bold) <= limit:
        return value
    while value and width(value + "…", size, bold) > limit:
        value = value[:-1]
    return value + "…"


def _people(row, profiles):
    def name(pid):
        p = profiles.get(pid)
        return f"#{p.shirt} {p.short_name}" if p else "Unknown player"

    if not row.player_id:
        return ""
    first = name(row.player_id)
    if row.source_type == "Substitution":
        return f"{first}  →  {name(row.other_id)}"
    if row.source_type == "TacklingGame":
        return f"{first} won vs {name(row.other_id)}"
    if row.source_type == "Foul" and row.other_id:
        return f"{first} on {name(row.other_id)}"
    return first


def _color(row):
    if row.source_type == "Caution":
        return "#fff272"
    if row.source_type == "Substitution":
        return "#a9c9ff"
    if row.source_type == "TacklingGame":
        return SECOND
    return MINT


def draw_markers(screen, layout, controls, profiles, clock):
    events = controls.events
    button = layout.events_button
    state = "hover" if controls.hover == "events" else "idle"
    label = f"Events  {len(events)}" if button.width >= u(84) else "Events"
    pill(screen, button, label, u(12 if button.width < u(90) else 14), state,
         active=controls.events_open, color=MINT)
    tip = None
    for x, y, target in layout.marker_groups(events, controls.playback):
        hover = controls.hover == target and not controls.events_open and not controls.dragging
        kind, value = target
        if kind == "group":
            badge = pg.Rect(0, 0, u(18), u(14))
            badge.center = x, y
            rounded(screen, badge, TEXT if hover else MINT, u(7))
            text(screen, str(len(value)), (x, y), u(11), INK, True, anchor="center")
            if hover:
                tip = x, y, MINT, f"Browse {len(value)} nearby events", ""
        else:
            row = events[value]
            r = u(5 if hover else 3.5)
            pg.draw.polygon(screen, _color(row), [(x, y-r), (x+r, y), (x, y+r), (x-r, y)])
            if hover:
                tip = x, y, _color(row), f"{clock(row.timestamp_us)}   {row.label}", _people(row, profiles)
    if tip:
        x, y, color, title, detail = tip
        w = min(max(width(title, u(13), True), width(detail, u(12))) + u(28), layout.transport.w)
        box = pg.Rect(0, 0, w, u(46 if detail else 30))
        box.midbottom = x, y - u(8)
        box.clamp_ip(screen.get_rect())
        rounded(screen, box, INK, u(10))
        rounded(screen, box, rgba(color, 155), u(10), max(1, u(1)))
        text(screen, title, (box.x + u(14), box.y + u(15)), u(13), TEXT, True)
        if detail:
            text(screen, _fit(detail, w - u(24), u(12)), (box.x + u(14), box.y + u(32)), u(12), SECOND)


def event_backdrop(screen, layout):
    """Capture the paused image once per open/resize. Hover only repaints content."""
    base = screen.copy()
    frost = blurred(base, 4 * max(1, round(layout.scale)), 10)
    shade = pg.Surface(base.get_size(), pg.SRCALPHA)
    shade.fill((6, 14, 20, 128))
    base.blit(shade, (0, 0))
    frost.blit(shade, (0, 0))
    glass(base, frost, layout.panel, u(22), tint=(24, 44, 58, 220))
    return base


def draw_events(screen, layout, controls, profiles, clock):
    panel, small = layout.panel, layout.small_panel
    events, playback = controls.events, controls.playback
    left = panel.left + u(18 if small else 24)
    size, sub = (u(13), u(12)) if small else (u(15), u(13))
    first = controls.event_page(layout)
    stop = min(first + layout.page_size, len(events))

    def state(key):
        return "pressed" if controls.pressed == key else "hover" if controls.hover == key else "idle"

    text(screen, "Match events", (left, layout.done.centery), u(18 if small else 22), TEXT, True)
    pill(screen, layout.done, "Done", u(13), state("done"), active=True)
    note = f"Half {playback.frame.period}   ·   {len(events)} in clip   ·   Seek to frame at or before event time"
    text(screen, note, (left, layout.done.bottom + u(14)), sub, SECOND)
    if not events:
        text(screen, "No supported events in this clip", panel.center, size, SECOND, anchor="center")

    for i, rect in enumerate(layout.event_rows[:stop-first], first):
        row = events[i]
        available = row.frame_index is not None
        focus = controls.event_cursor == i
        hover = controls.hover == ("event", i)
        if focus or hover:
            rounded(screen, rect, rgba(MINT, 32 if hover else 20), u(10))
            if focus:
                rounded(screen, rect, rgba(MINT, 160), u(10), max(1, u(1)))
        else:
            pg.draw.line(screen, "#3d5562",
                         (left, rect.top), (rect.right - u(10), rect.top))
        top, bottom = rect.centery - u(9), rect.centery + u(9)
        time = ("−" if row.timestamp_us < 0 else "") + clock(abs(row.timestamp_us))
        frame = f"Frame {playback.frames[row.frame_index].frame_id}" if available else "No frame"
        if available and width(frame, sub) > u(80 if small else 98):
            frame = f"F {playback.frames[row.frame_index].frame_id}"
        tabular(screen, time, (left, top), sub, TEXT if available else SECOND)
        text(screen, frame, (left, bottom), sub, SECOND if available else AMBER)
        x = left + u(86 if small else 104)
        right = rect.right - u(12)
        pg.draw.aacircle(screen, _color(row), (x, top), u(4))
        title = text(screen, row.label, (x + u(12), top), size, TEXT if available else SECOND, True)
        if row.team_id:
            team = _fit(row.team_id, right - title.right - u(8), sub)
            text(screen, team, (right, top), sub, SECOND, anchor="midright")
        if row.source_type == "Substitution":
            delta = "Change not observed" if small else "Change not observed in clip"
            if row.change_us is not None:
                diff = row.timestamp_us - row.change_us
                when = "after" if diff > 0 else "before"
                delta = f"{abs(diff)/1e6:.2f} s {when} change" if diff else "At change"
                if not small:
                    delta = "Logged " + delta.lower()
            right = text(screen, delta, (right, bottom), sub, SECOND, anchor="midright").left - u(8)
        who = _fit(_people(row, profiles), right - x, sub)
        text(screen, who, (x, bottom), sub, SECOND)

    y = layout.page_next.centery
    if len(events) > layout.page_size:
        text(screen, f"{first+1}–{stop} of {len(events)}", (left, y), sub, SECOND)
        for name, rect, title, enabled in (
                ("page_prev", layout.page_prev, "Prev", first > 0),
                ("page_next", layout.page_next, "Next", stop < len(events))):
            if enabled:
                pill(screen, rect, title, u(12), state(name))
            else:
                text(screen, title, rect.center, u(12), FAINT, anchor="center")
    else:
        text(screen, "↑ ↓  Select      Return  Seek      Esc  Close", (left, y), sub, SECOND)
