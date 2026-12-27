"""Bounded replay from the verified DFL/IDSSE v1 Köln–Bayern XML pair."""

from datetime import datetime, timedelta
from hashlib import sha256
from mmap import ACCESS_READ, mmap
from os import fstat
from pathlib import Path
import re
from threading import Lock
from xml.etree import ElementTree as ET

from .models import (BallObservation, PitchDimensions, PlayerObservation, PlayerProfile,
                     TeamKit, TrackingError, TrackingFrame, TrackingSequence)
from .validation import require, validate_sequence

SOURCE = "DFL/IDSSE v1"
MATCH = "DFL-MAT-J03WMX"
METADATA_SHA = "a884728647a564cf8b20e5223a1d04a5da6f6725e1e506c8651505327c197ba9"
POSITIONS_SHA = "d3dd92e509421a6466acb0a083c009035f1751bc5fd9ef42ffa8f20d01cf7d49"
RATE = 25
# Verified continuous N ranges in this exact release, inclusive.
HALVES = {1: ("firstHalf", 10000, 80707), 2: ("secondHalf", 100000, 175258)}


def _metadata(xml):
    info = ET.fromstring(xml).find("MatchInformation")
    general = info.find("General").attrib
    require(general["CompetitionId"] == "DFL-COM-000001" and general["MatchId"] == MATCH
            and general["Season"] == "2022/2023",
            "Expected the Bundesliga Köln–Bayern fixture")
    env = info.find("Environment")
    pitch = PitchDimensions(float(env.get("PitchX")), float(env.get("PitchY")))
    teams, profiles, kits = {}, {}, []
    for side in ("Home", "Guest"):
        key = general[side + "TeamId"]
        name = general[side + "TeamName"]
        team = info.find(f"Teams/Team[@TeamId='{key}']")
        require(team is not None and team.get("TeamName") == name, "Inconsistent club")
        teams[key] = name
        kits.append(TeamKit(name, team.get("PlayerShirtMainColor"), team.get("PlayerShirtSecondaryColor")))
        for p in team.findall("Players/Player"):
            pid = p.attrib["PersonId"]
            require(pid not in profiles, "Duplicate roster entry")
            full = f"{p.get('FirstName')} {p.get('LastName')}"
            profiles[pid] = PlayerProfile(pid, name, full, p.get("Shortname") or full,
                                          p.attrib["ShirtNumber"], p.get("PlayingPosition"))
    return pitch, teams, profiles, tuple(kits)


def _sample(data, index):
    return ET.fromstring(data[index:data.find(b"/>", index) + 2])


def _sets(data, section, pitch):
    end = data.find(b"</MetaData>") + len(b"</MetaData>")
    header = ET.fromstring(data[data.find(b"<MetaData "):end])
    require(header.get("MatchId") == MATCH, "Wrong positions match")
    size = header.find("PitchSize")
    require((float(size.get("X")), float(size.get("Y"))) == (pitch.length, pitch.width),
            "Position pitch differs from match metadata")
    for tag in re.finditer(rb"<FrameSet [^>]+>", data):
        attrs = ET.fromstring(tag[0][:-1] + b"/>").attrib
        require(attrs["MatchId"] == MATCH, "Wrong frame set match")
        if attrs["GameSection"] == section and attrs["TeamId"] != "referee":
            yield attrs, tag.end(), data.find(b"</FrameSet>", tag.end())


def _window(data, left, right, start, stop):
    # The pinned XML groups observations by subject in ascending N order.
    # Only parse the overlapping slice, including partial substitution spans.
    first = data.find(b"<Frame ", left, right)
    last = data.rfind(b"<Frame ", left, right)
    low = max(start, int(_sample(data, first).get("N")))
    high = min(stop - 1, int(_sample(data, last).get("N")))
    if low > high:
        return ()
    begin = data.find(f'<Frame N="{low}"'.encode(), left, right)
    end = data.find(f'<Frame N="{high}"'.encode(), begin, right)
    require(begin >= 0 and end >= begin, "Missing frame boundary")
    return ET.fromstring(b"<clip>" + data[begin:data.find(b"/>", end) + 2] + b"</clip>")


def _point(sample, pitch):
    x, y = sample.get("X"), sample.get("Y")
    if not x or not y:
        return None
    return pitch.length / 2 + float(x), pitch.width / 2 - float(y)


def _clip(data, metadata, half, start, stop):
    pitch, teams, profiles, kits = metadata
    section, base, _ = HALVES[half]
    players = {n: [] for n in range(start, stop)}
    balls, stamps = {}, {}
    origin = None
    for attrs, left, right in _sets(data, section, pitch):
        team, pid = attrs["TeamId"], attrs["PersonId"]
        if team == "BALL":
            origin = _sample(data, data.find(b"<Frame ", left, right)).attrib["T"]
        else:
            require(pid in profiles and profiles[pid].team_id == teams.get(team),
                    f"Roster mismatch for {pid}")
        for sample in _window(data, left, right, start, stop):
            n, stamp = int(sample.attrib["N"]), sample.attrib["T"]
            require(stamps.setdefault(n, stamp) == stamp, f"Timestamp conflict at {n}")
            point = _point(sample, pitch)
            status = "unknown" if point is not None else "missing"
            if team == "BALL":
                require(n not in balls, "Duplicate ball sample")
                flag = sample.get("BallStatus")
                require(flag in (None, "0", "1"), f"Unexpected ball status at {n}")
                z = sample.get("Z")
                try:
                    height = float(z) if z and point is not None else None
                except ValueError:
                    raise TrackingError(f"Invalid ball height at {n}") from None
                require(height is None or 0 <= height < 100, f"Invalid ball height at {n}")
                balls[n] = BallObservation(point, status, height,
                                           alive=None if flag is None else flag == "1")
            else:
                players[n].append(PlayerObservation(pid, teams[team], point, status, pid))

    require(origin is not None, "Missing period clock")
    epoch = datetime.fromisoformat(origin)
    frames = []
    for n, observations in players.items():
        require(n in stamps, f"No timestamp for frame {n}")
        elapsed = (datetime.fromisoformat(stamps[n]) - epoch) // timedelta(microseconds=1)
        require(elapsed == (n - base) * 40_000, f"Unexpected source interval at {n}")
        require(all(sum(p.team_id == team for p in observations) == 11 for team in teams.values()),
                f"Incomplete lineup at {n}")
        frames.append(TrackingFrame(n, elapsed, half, tuple(observations),
                                    balls.get(n, BallObservation(None, "missing"))))
    sequence = TrackingSequence(f"{MATCH}-{start}-{stop}", SOURCE, "centre, metres, +y up",
                                pitch, tuple(teams.values()), tuple(frames), RATE, MATCH,
                                tuple(profiles.values()), kits, origin)
    validate_sequence(sequence)
    return sequence


# One verified release per process. Keep no file handle, mapping or sample data.
_verification_lock = Lock()
_verified_positions = None


def _identity(file):
    stat = fstat(file.fileno())
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns,
            POSITIONS_SHA)


def _verify_positions(file, data):
    global _verified_positions
    with _verification_lock:
        identity = _identity(file)
        if identity != _verified_positions:
            require(sha256(data).hexdigest() == POSITIONS_SHA, "Expected original J03WMX positions.xml")
            require(_identity(file) == identity, "Positions changed during verification")
            _verified_positions = identity
        return identity


def load_koln_bayern(directory, *, half=1, start=0, seconds=60):
    """Load up to five minutes, starting at an integer second within a half."""
    require(type(half) is int and half in HALVES, "Choose half 1 or 2")
    require(type(start) is int and start >= 0, "Start must be a non-negative whole second")
    require(type(seconds) is int and 1 <= seconds <= 300, "Choose 1–300 seconds")
    _, base, last = HALVES[half]
    first = base + start * RATE
    require(first <= last, f"Half {half} ends at {(last - base) / RATE:g} seconds")
    directory = Path(directory)
    try:
        xml = (directory / "match.xml").read_bytes()
        require(sha256(xml).hexdigest() == METADATA_SHA, "Expected original J03WMX match.xml")
        metadata = _metadata(xml)
        with (directory / "positions.xml").open("rb") as file:
            require(file.read(1), "Empty positions.xml")
            with mmap(file.fileno(), 0, access=ACCESS_READ) as data:
                identity = _verify_positions(file, data)
                clip = _clip(data, metadata, half, first, min(first + seconds * RATE, last + 1))
                require(_identity(file) == identity, "Positions changed during clip read")
                return clip
    except OSError as exc:
        raise TrackingError("Cannot read J03WMX files. See data/TRACKING.md for setup.") from exc
