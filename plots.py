"""Static, headless single-match report. Import plotting packages only on request."""

from pathlib import Path
from tempfile import TemporaryDirectory

from export import ExportError
from shots import timeline, write_tables

INK, MUTED, PAPER = "#142c39", "#526876", "#f7f8f4"
COLORS = ("#00796e", "#b94720")


def positions(data):
    """Keep stoppage time visible without reversing the clock at the next kickoff."""
    rows = data["shots"]
    if data["axis"] == "shot_order":
        return list(range(1, len(rows) + 1)), [], max(1, len(rows))
    points, boundaries = [], []
    offset = 0
    periods = max([2] + [r["period"] for r in rows])
    for period, end in enumerate((45, 90, 105, 120)[:periods], 1):
        times = [r["minute"] + (r["second"] or 0) / 60 for r in rows if r["period"] == period]
        points.extend(t + offset for t in times)
        offset += max(0, max(times, default=end) - end)
        if period < periods:
            boundaries.append((end + offset, end))
    return points, boundaries, end + offset


def figure(result, data):
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D
    from mplsoccer import VerticalPitch

    fig = Figure(figsize=(12, 10), facecolor=PAPER)
    def label(x, y, text, size=11, color=INK, bold=False, align="left"):
        fig.text(x, y, text, fontsize=size, color=color, ha=align,
                 weight="bold" if bold else "normal", parse_math=False)

    rows = data["shots"]
    teams = data["teams"]
    half = all(r["location"] is None or r["location"][0] >= 60 for r in rows)
    label(.05, .954, "MATCHLENS    /    SHOT ANALYSIS", 11, INK, True)
    label(.95, .954, f"{result.competition}   ·   {result.season}   /   {result.date}", 11, MUTED, align="right")
    fig.add_artist(Line2D([.05, .95], [.935, .935], transform=fig.transFigure, color="#cedbd6"))
    points, boundaries, end = positions(data)
    ax = fig.add_axes([.08, .105, .84, .21], facecolor=PAPER)
    for i, (team, color) in enumerate(zip(teams, COLORS)):
        x = .05 + i * .46
        label(x, .89, team["name"], 18 if len(team["name"]) < 23 else 12, color, True)
        label(x + .44, .89, str(team["official_goals"]), 22, color, True, "right")
        stats = f'{team["shots"]} shots     /     {team["on_target"]} on target     /     {team["xg"]:.2f} known xG'
        label(x, .857, stats, 12, INK, True)
        pitch = VerticalPitch(pitch_type="statsbomb", half=half, pitch_color="#e2ece6",
                              line_color="#92aaa2", linewidth=1.2, pad_top=5, pad_bottom=3)
        field = fig.add_axes([x, .425, .44, .415])
        pitch.draw(ax=field)
        selected = [(p, r) for p, r in zip(points, rows) if r["team_id"] == team["team_id"]]
        xs = [0] + [p for p, _ in selected] + [end]
        ys = [0] + [r["cumulative_xg"] for _, r in selected] + [team["xg"]]
        ax.step(xs, ys, where="post", color=color, lw=2.5, linestyle="--" if i else "-")
        for p, r in selected:
            goal = r["outcome"] == "Goal"
            missing = r["xg"] is None
            marker = "*" if goal else "o"
            if r["location"] is not None:
                size = 105 if missing else 40 + 1050 * r["xg"]
                artist = pitch.scatter(*r["location"], ax=field, marker=marker,
                                       s=size + (210 if goal else 0), lw=1.5,
                                       facecolors="none" if missing else color,
                                       edgecolors=INK if missing or goal else "white",
                                       alpha=.9 if goal else .73, zorder=5 if goal else 3)
                artist.set_gid(r["event_id"])
            if goal or missing:
                ax.scatter(p, r["cumulative_xg"], marker=marker, s=185 if goal else 70,
                           edgecolors=INK, facecolors=PAPER if missing else color,
                           zorder=5, clip_on=False, gid=r["event_id"])
        # Flag near-coincident attempts without moving their source coordinates.
        locations = [r["location"] for _, r in selected if r["location"] is not None]
        covered = set()
        for j, (sx, sy) in enumerate(locations):
            if j in covered:
                continue
            close = {k for k, (u, v) in enumerate(locations)
                     if k not in covered and (sx-u)**2 + (sy-v)**2 < 1}
            if len(close) > 1:
                covered.update(close)
                dx = 34 if sy < 55 else -34
                field.annotate(f"{len(close)} shots", (sy, sx), xytext=(dx, -27),
                               textcoords="offset points", ha="left" if dx > 0 else "right",
                               color=INK, fontsize=9, weight="bold", zorder=7,
                               arrowprops=dict(arrowstyle="-", color=INK, shrinkB=10))
        label(x, .404, f'{team["missing_locations"]} unlocated   ·   {team["missing_xg"]} missing xG   ·   '
              f'{team["unknown_outcomes"]} unclassified', 10, MUTED)

    label(.05, .35, "Cumulative known xG", 16, INK, True)
    label(.95, .35, "●  Shot     ★  Goal     ○  Missing xG     /     Larger markers indicate higher xG", 10, MUTED, align="right")
    ax.set_xlim(0, end * 1.008)
    fig.add_artist(Line2D([.05, .08], [.058, .058], transform=fig.transFigure, color=COLORS[0], lw=2))
    fig.add_artist(Line2D([.32, .35], [.058, .058], transform=fig.transFigure, color=COLORS[1], lw=2, ls="--"))
    label(.09, .054, teams[0]["name"], 10, COLORS[0], True)
    label(.36, .054, teams[1]["name"], 10, COLORS[1], True)
    ax.set_ylim(0, max(.5, max(t["xg"] for t in teams) * 1.15))
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=MUTED, pad=7)
    ax.grid(axis="y", color="#d3dfdc")
    ax.set_axisbelow(True)
    if data["axis"] == "minute":
        ticks = [0, 15, 30, 45, 60, 75, 90]
        if len(boundaries) > 1:
            ticks += [105] if len(boundaries) == 2 else [105, 120]
        axis = [t + max([0] + [pos - m for pos, m in boundaries if m < t]) for t in ticks]
        ax.set_xticks(axis, [f"{t}′" for t in ticks])
        for pos, _ in boundaries:
            ax.axvline(pos, color="#94a7a5", linestyle=":", lw=1.5)
    else:
        from matplotlib.ticker import MaxNLocator
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        label(.95, .054, "Shot order · incomplete clock data", 10, MUTED, align="right")
    label(.05, .022, "StatsBomb event data    /    Both teams attack upwards    /    Shootouts excluded", 10, MUTED)
    label(.95, .022, f"Match {result.match_id}", 10, MUTED, align="right")
    return fig


def write_report(result, directory):
    path = Path(directory)
    if path.exists():
        raise ExportError(f"Choose a new report directory: {path}")
    data = timeline(result)
    try:
        fig = figure(result, data)
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as temp:
            write_tables(data, temp)
            fig.savefig(Path(temp) / "shot-report.png", dpi=160)
            Path(temp).rename(path)
    except ImportError as exc:
        raise ExportError("Install plotting dependencies with python -m pip install -r requirements-plots.txt") from exc
    except OSError as exc:
        raise ExportError(f"Cannot save report: {exc}") from exc
