"""Clip-local DFL events for the pinned J03WMX release. No playback or display code."""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

from . import idsse
from .models import TrackingError, TrackingSequence
from .validation import require

EVENTS_SHA = "6f9741ea62e9dee35b604942e1dad2ac0a4dc3fce14ef2f3858aa12b74dafe00"
# First ball samples in the pinned positions file, independent of the event kickoffs.
ORIGINS = {1: "2023-05-27T13:30:12.600+00:00", 2: "2023-05-27T14:35:43.360+00:00"}
STEP_US = 1_000_000 // idsse.RATE
RESTARTS = {"KickOff": "Kickoff", "CornerKick": "Corner", "ThrowIn": "Throw-in",
            "FreeKick": "Free kick", "GoalKick": "Goal kick"}
SHOTS = {"SuccessfulShot": "Goal", "ShotWide": "Shot wide", "SavedShot": "Shot saved",
         "BlockedShot": "Shot blocked", "ShotWoodWork": "Woodwork"}


@dataclass(frozen=True, slots=True)
class ClipEvent:
    event_id: str
    source_type: str
    period: int
    timestamp_us: int  # signed, relative to this half's first tracking sample
    frame_index: int | None  # clip-local index, never a DFL frame number
    label: str
    team_id: str | None = None  # club name, as in TrackingSequence
    player_id: str | None = None
    other_id: str | None = None
    change_us: int | None = None  # observed substitution boundary in the same half clock


def _time(value):
    stamp = datetime.fromisoformat(value)
    require(stamp.utcoffset() is not None, "Missing DFL timezone")
    return stamp


def _action(node, teams, roster):
    """Resolve only supported actions. Nested plays never create extra events."""
    def person(element, field="Player", club="Team"):
        pid = element.attrib[field]
        team = teams[element.attrib[club]]
        require(pid in roster and roster[pid].team_id == team, "Event player or team mismatch")
        return pid

    tag = node.tag
    other = None
    if tag in RESTARTS or tag in ("Penalty", "ShotAtGoal"):
        play = node if tag == "ShotAtGoal" else node[0]
        if tag != "ShotAtGoal":
            require(play.tag == ("ShotAtGoal" if tag == "Penalty" else "Play"), "Invalid restart")
            require(node.get("Team", play.get("Team")) == play.get("Team"), "Restart team mismatch")
        actor = person(play)
        if tag in RESTARTS:
            label = RESTARTS[tag]
        else:
            label = SHOTS[play[0].tag]
            if tag == "Penalty":
                label = "Penalty goal" if label == "Goal" else "Penalty · " + label
    elif tag == "Foul":
        label, actor = "Foul", person(node, "Fouler", "TeamFouler")
        if "Fouled" in node.attrib:
            other = person(node, "Fouled", "TeamFouled")
    elif tag == "TacklingGame":
        label = {"ground": "Ground duel", "air": "Aerial duel"}[node.attrib["Type"]]
        actor = person(node, "Winner", "WinnerTeam")
        other = person(node, "Loser", "LoserTeam")
    elif tag == "Substitution":
        label = "Substitution"
        actor, other = person(node, "PlayerOut"), person(node, "PlayerIn")
        require(actor != other, "Invalid substitution")
    elif tag == "Caution" and node.get("CardColor") == node.get("CardRating") == "yellow":
        label, actor = "Yellow card", person(node)
    elif tag in ("Offside", "GoalDisallowed"):
        label = "Offside" if tag == "Offside" else "Goal disallowed"
        actor = person(node)
    elif tag == "FinalWhistle":
        return "Half-time" if node.get("GameSection") == "firstHalf" else "Full-time", None, None
    else:
        return None
    return label, actor, other


def _changes(frames):
    previous = {p.track_id for p in frames[0].players}
    for frame in frames[1:]:
        current = {p.track_id for p in frame.players}
        if current != previous:
            yield frame.timestamp_us, previous - current, current - previous
        previous = current


def _align(root, sequence, teams, roster):
    frames = sequence.frames
    half = frames[0].period
    section, base, last = idsse.HALVES[half]
    origin = _time(sequence.period_start_utc)
    require(origin == _time(ORIGINS[half]), "Unexpected DFL period origin")
    times = [f.timestamp_us for f in frames]
    for i, frame in enumerate(frames):
        require(frame.period == half and not frame.gap_before and base <= frame.frame_id <= last
                and frame.timestamp_us == (frame.frame_id - base) * STEP_US == times[0] + i * STEP_US,
                "Invalid DFL event alignment grid")

    def boundary(tag):
        found = [e for e in root if e[0].tag == tag and e[0].get("GameSection") == section]
        require(len(found) == 1, "Ambiguous DFL half boundary")
        return _time(found[0].attrib["EventTime"])

    start, end = boundary("KickOff"), boundary("FinalWhistle")
    require(start < end, "Invalid DFL half boundaries")
    changes = tuple(_changes(frames))
    seen, rows = set(), []
    for event in root:
        eid = event.attrib["EventId"]
        require(event.tag == "Event" and len(event) == 1 and event.get("MatchId") == idsse.MATCH
                and eid and eid not in seen, "Invalid or duplicate DFL event")
        seen.add(eid)
        node = event[0]
        if node.tag == "Delete":
            continue
        stamp = _time(event.attrib["EventTime"])
        if not start <= stamp <= end:
            continue
        elapsed = (stamp - origin) // timedelta(microseconds=1)
        # The first kickoff precedes tracking. Show it without snapping it to frame zero.
        pre_roll = times[0] == 0 and elapsed < 0 and node.get("GameSection") == section
        if not pre_roll and not times[0] <= elapsed < times[-1] + STEP_US:
            continue
        action = _action(node, teams, roster)
        if action is None:
            continue
        label, actor, other = action
        team = roster[actor].team_id if actor else None
        index = None if pre_roll else bisect_right(times, elapsed) - 1
        change = None
        if node.tag == "Substitution":
            change = next((us for us, out, incoming in changes if actor in out and other in incoming), None)
        rows.append(ClipEvent(eid, node.tag, half, elapsed, index, label, team, actor, other, change))
    return tuple(sorted(rows, key=lambda r: (r.timestamp_us, r.event_id)))


def load_clip_events(directory, sequence: TrackingSequence) -> tuple[ClipEvent, ...]:
    """Bind optional event XML to an unmodified clip returned by load_koln_bayern."""
    require(sequence.source == idsse.SOURCE and sequence.match_id == idsse.MATCH
            and sequence.frames and sequence.sample_rate_hz == idsse.RATE, "Expected a J03WMX clip")
    try:
        xml = (Path(directory) / "events.xml").read_bytes()
        require(sha256(xml).hexdigest() == EVENTS_SHA, "Expected original J03WMX events.xml")
        match = (Path(directory) / "match.xml").read_bytes()
        require(sha256(match).hexdigest() == idsse.METADATA_SHA, "Expected original J03WMX match.xml")
        _, teams, roster, _ = idsse._metadata(match)
        require(sequence.profiles == tuple(roster.values()) and sequence.teams == tuple(teams.values()),
                "Event roster differs from tracking")
        return _align(ET.fromstring(xml), sequence, teams, roster)
    except TrackingError:
        raise
    except (OSError, ET.ParseError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise TrackingError("Cannot read J03WMX events. See data/TRACKING.md") from exc
