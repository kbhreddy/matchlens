"""Optional passing graphics. Full directed network is preserved in passing.json."""

from pathlib import Path
from tempfile import TemporaryDirectory

from export import ExportError
from passing import write_pass_json
from plots import COLORS, INK, MUTED, PAPER


def _network(ax, team, color):
    from collections import Counter
    from matplotlib.colors import LinearSegmentedColormap

    involvement = Counter()
    weights = {}
    for edge in team["edges"]:
        a, b, n = edge["sender"], edge["recipient"], edge["weight"]
        involvement[a] += n
        involvement[b] += n
        weights[a, b] = n
    ids = sorted(involvement, key=lambda pid: (-involvement[pid], pid))[:8]
    if not ids:
        ax.set_axis_off()
        ax.text(.5, .5, "No confirmed player connections", ha="center", color=MUTED)
        return
    names = {p["player_id"]: p["name"] for p in team["players"]}
    labels = []
    for i, pid in enumerate(ids, 1):
        words = (names[pid] or str(pid)).replace("''", "'").split()
        display = words[0] if len(words) == 1 else f"{words[0]} {words[-1]}"
        if len(display) > 17:
            display = f"{words[0][0]}. {words[-1][:14]}"
        labels.append(f"{i}  {display}")
    matrix = [[weights.get((a, b), 0) for b in ids] for a in ids]
    maximum = max(weights.values())
    ax.imshow(matrix, aspect="auto", vmin=0, vmax=maximum,
              cmap=LinearSegmentedColormap.from_list("weight", ["#edf1ed", color]))
    ax.set_yticks(range(len(ids)), labels)
    ax.set_xticks(range(len(ids)), range(1, len(ids)+1))
    ax.xaxis.tick_top()
    ax.tick_params(length=0, labelsize=9, colors=INK, pad=6)
    ax.spines[:].set_visible(False)
    for i, row in enumerate(matrix):
        for j, count in enumerate(row):
            ax.text(j, i, str(count) if count else ("—" if i == j else "·"),
                    ha="center", va="center", size=9,
                    color="white" if count > maximum * .6 else INK)


def pass_figure(result, report):
    from matplotlib.figure import Figure
    from matplotlib.collections import LineCollection
    from mplsoccer import Pitch

    fig = Figure(figsize=(13, 11), facecolor=PAPER)
    def label(x, y, text, size=10, color=INK, bold=False):
        fig.text(x, y, text, size=size, color=color, weight="bold" if bold else "normal",
                 parse_math=False)

    label(.05, .955, "MATCHLENS    /    PASSING ANALYSIS", 12, INK, True)
    label(.57, .955, f"{result.competition}   ·   {result.season}    /    {result.date}", 11, MUTED)
    for i, (team, color) in enumerate(zip(report["teams"], COLORS)):
        x = .05 + .47*i
        label(x, .902, team["name"], 19, color, True)
        rate = "N/A" if team["accuracy"] is None else f'{team["accuracy"]:.1%}'
        label(x, .871, f'{team["attempts"]} attempts     /     {team["completed"]} completed'
              f'     /     {rate} accuracy', 12, INK, True)
        ax = fig.add_axes([x, .515, .43, .34])
        pitch = Pitch(pitch_type="statsbomb", pitch_color="#e5ede8", line_color="#97aaa2",
                      linewidth=1, pad_left=2, pad_right=2, pad_top=2, pad_bottom=2)
        pitch.draw(ax=ax)
        for status, shade, alpha in [(True, color, .29), (False, "#593b83", .4), (None, INK, .8)]:
            paths = [(p["start"], p["end"]) for p in report["passes"]
                     if p["team_id"] == team["team_id"] and p["completed"] is status
                     and p["start"] is not None and p["end"] is not None]
            if paths:
                ax.add_collection(LineCollection(paths, colors=shade, alpha=alpha, lw=.85, zorder=3))
                ax.scatter(*zip(*(end for _, end in paths)), s=6, color=shade, alpha=.65, zorder=4)
        label(x, .494, "● Complete", 10, color, True)
        label(x+.095, .494, "● Incomplete", 10, "#593b83", True)
        label(x+.2, .494, f'● Unknown ({team["unknown"]})     /     {team["unmapped"]} unmapped')
        label(x, .444, f'{team["network_passes"]} linked passes', 14, INK, True)
        label(x+.205, .445, f'Accuracy based on {team["denominator"]} known outcomes', 9, MUTED)
        _network(fig.add_axes([x+.137, .117, .29, .273]), team, color)
    label(.05, .068, "Read across each sender’s row to the numbered recipient column. Cells count completed passes. Shading scales within each team.", 10)
    label(.05, .036, "StatsBomb   /   Teams attack right. Dots mark pass ends. Networks show up to eight players by sent + received linked passes.", 10, MUTED)
    return fig


def write_pass_report(result, report, directory):
    path = Path(directory)
    if path.exists():
        raise ExportError(f"Choose a new report directory: {path}")
    try:
        fig = pass_figure(result, report)
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as temp:
            write_pass_json(report, Path(temp) / "passing.json")
            fig.savefig(Path(temp) / "passing.png", dpi=150)
            Path(temp).rename(path)
    except ImportError as exc:
        raise ExportError("Install plotting packages from requirements-plots.txt") from exc
    except OSError as exc:
        raise ExportError(f"Cannot save pass report: {exc}") from exc
