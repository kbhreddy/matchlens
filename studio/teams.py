"""Team colour identities and which side of the pitch each team occupies.

Colours come from, in order: colours supplied with the data (for example a
provider's kit colours), the registry below, then a neutral fallback. The
registry holds only the fictional demo clubs. Real clubs must take their
colours from provider metadata or a reviewed entry; none are guessed here.
"""

from dataclasses import dataclass

from .theme import GRASS, INK, PAPER, TEAMS


@dataclass(frozen=True)
class Kit:
    primary: str
    secondary: str


# Fictional demo clubs only. Primaries keep the established teal and burnt orange.
REGISTRY = {
    "Northbank FC": Kit("#00796e", "#bfeee0"),
    "Harbour United": Kit("#b94720", "#f2c14e"),
}
FALLBACK = (Kit(TEAMS[0], PAPER), Kit(TEAMS[1], PAPER))

def _rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def luminance(color):
    """WCAG relative luminance, 0 (black) to 1 (white)."""
    def channel(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in _rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def label_color(fill):
    """White or ink, whichever reads better on the marker fill."""
    return "#ffffff" if contrast(fill, "#ffffff") >= contrast(fill, INK) else INK


def needs_outline(fill):
    """Light kits (white, gold) vanish on the light pitch; they get a thin dark outline."""
    return contrast(fill, GRASS) < 1.8


def ring_color(kit):
    """The secondary colour rings the marker unless it would blur into the fill."""
    return kit.secondary if contrast(kit.secondary, kit.primary) >= 1.4 else PAPER


def distance(a, b):
    return sum((x - y) ** 2 for x, y in zip(_rgb(a), _rgb(b))) ** .5


def kits(teams, supplied=None):
    """Map each team to its kit. Supplied colours win, then the registry, then fallbacks.

    If the two primaries are too close to tell apart, the second team uses its
    secondary colour as its marker fill.
    """
    supplied = supplied or {}
    result = {}
    for i, team in enumerate(teams):
        result[team] = supplied.get(team) or REGISTRY.get(team) or FALLBACK[i % 2]
    if len(teams) == 2:
        home, away = (result[t] for t in teams)
        if distance(home.primary, away.primary) < 90 and distance(home.primary, away.secondary) >= 90:
            result[teams[1]] = Kit(away.secondary, away.primary)
    return result


def sides(sequence):
    """Which team is on the left in each period, from the first sample of that period.

    Uses the mean x of each team's tracked positions. Returns {period: (left, right)}.
    Falls back to the listed team order when a period has no usable positions.
    """
    result = {}
    teams = sequence.teams
    for frame in sequence.frames:
        if frame.period in result:
            continue
        means = {}
        for team in teams:
            xs = [p.position[0] for p in frame.players if p.team_id == team and p.position is not None]
            if xs:
                means[team] = sum(xs) / len(xs)
        if len(means) == len(teams) == 2:
            result[frame.period] = tuple(sorted(teams, key=lambda t: means[t]))
        else:
            result[frame.period] = tuple(teams)
    return result
