# MatchLens tracking data

MatchLens provides a Python 3.13 standard-library API. Run from the project root.

```python
from tracking import load_synthetic

sequence = load_synthetic("examples/tracking/demo.json")
print(sequence.source, len(sequence.frames), sequence.frames[0].ball)
```

The [demo](../examples/tracking/demo.json) is entirely fictional. Northbank FC
and Harbour United are unrelated to any real fixture. All motion was authored
for this demo independently of the V2 event examples. It covers 375 samples at
25 Hz from 0 through 14.96 s. Track H07 is missing at frames 200–214 and the
ball at 304–313. These gaps exercise display behavior.

## Tracking conventions

All loaders return a validated, immutable TrackingSequence. Call
`validate_sequence(sequence)` for manually constructed records. Invalid
data raises TrackingError. Screen projection belongs to the renderer.

- Positions are metres from the top left with x increasing right, y down.
  The pitch is fixed through period changes. Keep finite points beyond
  pitch lines without clipping or inferring why they occur.
- Frame IDs and integer microsecond timestamps increase strictly within
  each period. Periods increase and may reset their clocks and IDs. The
  nominal rate is descriptive. Preserve variable intervals. Break trails at
  period changes, explicit gaps, track changes and missing samples.
- Track IDs identify a sequence-local track. Verified player IDs are optional
  and unique per frame. Team IDs can be unknown. A new identity requires
  a new track. A missing slot alone cannot establish substitution or occlusion.
- Positions may be observed, estimated, interpolated, synthetic or of
  unknown provenance. Missing observations use status missing and no
  position. Zero is a valid coordinate. Confidence is optional in [0, 1].
  Ball height, when available, is in metres. Loaders preserve gaps.

## Playback timing

`tracking.playback.Playback` uses an elapsed clip clock in integer microseconds.
The first sample is at clip time zero, even if its source time is nonzero.
The playhead advances from a monotonic anchor at the selected speed. Binary
search selects the latest sample at or before the playhead. The final sample
ends playback (14.96 s in the demo). Rendering frequency affects how many
samples are displayed. It does not determine elapsed clip time.

Within each period the playback engine selects unmodified source samples.
The Studio alone interpolates players and the ball while playing, for
synthetic samples and for Bundesliga samples (status `unknown`). For two positions no more than 40 ms apart, it draws a
straight line using the elapsed fraction of the interval. The same
display position is used for hit testing and the tip of the trail.
This visual transition supplies no evidence about a real trajectory.
The sample time and card values always refer to the preceding or exact
source sample. Pausing, stepping or dragging shows exact positions.

Interpolation stops at period boundaries, explicit gaps, missing positions,
estimated or interpolated statuses, a dead ball on either side (stoppages
and restart jumps), longer intervals and changes to track, player
or team identity. When a frame has `gap_before`, the previous sample remains
visible for at most one nominal interval. Any remaining gap is blank until
the new sample. Unflagged irregular intervals hold the previous sample.
Periods are joined one nominal interval apart without including half-time.
The display uses the original period and timestamp. Without a nominal rate
the boundary interval is one microsecond. This convention is only for replay.

## Synthetic JSON 1.0.0

The compact format is dedicated to fictional fixtures. Required fields are
`tracking_version` ("1.0.0"), `source` ("synthetic"), `sequence_id`,
`pitch_m` ([length, width]), `teams` (unique strings), `tracks` (track ID to
team ID or null), `sample_rate_hz` (positive number or null) and `frames`.
Each frame contains `frame_id`, `timestamp_us`, `period` (starting at 1 or
later), `gap_before` (boolean), `players` (every track keyed by ID) and `ball`.
Player and ball values are [x, y] or null. Use separate adapters for measured data.

## Bundesliga demo priority

Apply the [Big Five selection rules](../PROJECT_PLAN.md#permanent-competition-scope).
The first real tracking source is the [DFL/IDSSE dataset, version 1](https://doi.org/10.6084/m9.figshare.28196177.v1).
Both verified fixtures are Bundesliga matchday 34, 2022/23. Studio currently accepts only the first fixture.

| Priority | Match | DFL match ID | Official files |
| --- | --- | --- | --- |
| 1 | 1. FC Köln vs FC Bayern München | DFL-MAT-J03WMX | [Metadata](https://ndownloader.figshare.com/files/51643475) · [Positions](https://ndownloader.figshare.com/files/51643514) |
| 2 | VfL Bochum 1848 vs Bayer 04 Leverkusen | DFL-MAT-J03WN1 | [Metadata](https://ndownloader.figshare.com/files/51643472) · [Positions](https://ndownloader.figshare.com/files/51643517) |

For this release, verify Bundesliga competition ID `DFL-COM-000001` in match
metadata and match the position file to the selected match ID. Exclude the
five 2. Bundesliga fixtures. Keep raw XML under ignored data/raw/tracking/.
Credit DFL and [Bassek et al. (2025)](https://doi.org/10.1038/s41597-025-04505-y),
link [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and identify
changes such as clipping and coordinate conversion when sharing derived work.

### Koln Bayern setup

Download the two original XML files once from Figshare (about 419 MB).
Run from the project root. The files remain local and ignored by Git.

```sh
dir=data/raw/tracking/J03WMX
mkdir -p "$dir"
curl -fL https://ndownloader.figshare.com/files/51643475 -o "$dir/match.xml"
curl -fL https://ndownloader.figshare.com/files/51643514 -o "$dir/positions.xml"
python -m studio --match koln-bayern
```

The standalone API also works without graphics packages.

```python
from tracking import load_koln_bayern
clip = load_koln_bayern("data/raw/tracking/J03WMX", half=2, start=990, seconds=30)
print(clip.period_start_utc, clip.frames[0].frame_id, clip.frames[0].timestamp_us)
```

- The adapter pins both SHA-256 digests in `tracking/idsse.py` and checks
  season, competition, match, pitch, roster and timestamp agreement. The
  memory-mapped reader relies on this release's ordered XML and continuous
  frame ranges. Edited XML and other fixtures are unsupported.
- Choose `--half 1` or `--half 2`. Use whole seconds from that half's first
  sample for `--start` (0–2828 or 0–3010 respectively). The clip includes
  its start and excludes its end. `--seconds` accepts 1–300 and stops at
  the last sample of the half. `--frame` indexes the loaded clip from zero.
- DFL frame numbers N run from 10000 to 80707 and 100000 to 175258.
  The displayed clock resets each half. Add each frame's `timestamp_us`
  to `period_start_utc` to recover its XML timestamp T. All 145,967 aligned
  samples have 40 ms intervals within their half.
- DFL/IDSSE data adapted for display under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  We clip in time and convert centre-origin metres to
  `(52.5 + X, 34 - Y)` on the 105 × 68 m pitch. We retain out-of-play
  coordinates and ball height (Z, metres) and omit officials and provider
  motion metrics. `BallStatus` becomes `BallObservation.alive`: during a
  stoppage the source holds the ball where play stopped, then jumps to the
  restart spot. Studio draws that held ball hollow, marks the recorded
  restart spot and names its type only from a matching DFL restart event.
  Nothing estimates the ball's path during a stoppage.
  The source does not establish per-point measurement quality for Studio.
  Positions use status `unknown`, with no confidence. Stored positions are
  never smoothed; display-only blending is described under playback timing.
  The UI label Tracked means coordinates are present.
- DFL PersonId identifies both the track and the roster entry. Team IDs
  resolve to the unique club names used throughout Studio. The card uses
  the supplied PlayingPosition code, independent of current location.
  Substitutes have separate tracks. A player outside their active frame
  range creates no gap warning. Missing coordinates within a slot remain
  missing. Player pictures are unavailable.
- Run `python -m unittest discover -s tests -p test_idsse.py`. Portable
  tests use fabricated samples. Local integration checks run when the
  position file is installed.

### Koln Bayern event feed

The [DFL/IDSSE v1 manifest](https://api.figshare.com/v2/articles/28196177/versions/1)
lists [event file 51643493](https://ndownloader.figshare.com/files/51643493)
alongside the verified metadata and positions. Credit DFL and
[Bassek et al.](https://doi.org/10.1038/s41597-025-04505-y) under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The optional original XML stays under ignored data/raw/. Studio still requires
only the pair above. To repeat the local investigation after installing that pair,
use a fresh destination for the event file.

```sh
dir=data/raw/tracking/J03WMX
curl -fL --no-clobber https://ndownloader.figshare.com/files/51643493 -o "$dir/events.xml"
python -m unittest discover -s tests -p test_idsse_events.py -v
```

The 776,578-byte file matches the manifest MD5 `2d88e180a1f63c7e4157feb980fc7255`.
The adapter pins SHA-256 and checks match, roster and half clocks.
All 1,715 Event elements have unique IDs and carry DFL-MAT-J03WMX.
Player, recipient, substitution and duel IDs resolve to the roster.
Use the same directory and verified clip for the optional event adapter.

```python
from tracking import load_koln_bayern
from tracking.idsse_events import load_clip_events

folder = "data/raw/tracking/J03WMX"
clip = load_koln_bayern(folder, half=2, start=990, seconds=30)
for row in load_clip_events(folder, clip):
    if row.frame_index is not None:
        print(row.label, row.timestamp_us, clip.frames[row.frame_index].frame_id)
```

The adapter creates a separate ordered tuple for the loaded clip. Each row
preserves the provider event ID, original action type, period, signed offset
from the half origin and relevant DFL person IDs. Team IDs resolve to the
same club names used in Studio. Use only with the matching unmodified clip.
The event file is optional for replay. A rejected file disables events with
a warning. Explicit `--events` reports a startup error if loading fails.

- Each 25 Hz sample covers 40 ms starting at its timestamp. The lookup
  floors the event offset to that grid within the loaded half and clip.
  It never interpolates or shifts samples. The event clock and tracking
  clock can differ even when the lookup is exact. A seek identifies the
  frame for the log time, without claiming the physical action occurred
  on that frame.
- Supported actions include shots and goals, disallowed goals, kickoffs,
  throw-ins, corners, goal kicks, free kicks, penalties, ground and aerial
  duels, fouls, offsides, yellow cards, substitutions and whistles.
  Penalties and nested restarts each yield one row. Duels identify winner
  and opponent. They do not establish a StatsBomb tackle classification.
  Unmapped actions including ordinary passes, VAR review records and
  negative decisions are omitted. The list is a selection of events.
  A quiet clip can have no supported events.
- There are 108 Delete entries and 199 adjacent timestamp reversals in file
  order. The adapter excludes deletion markers and sorts by event time
  and source ID.
- Resolve timezone offsets before comparing EventTime with position T.
  Only two KickOff entries specify GameSection. Relative to the first tracked
  sample, these kickoffs occur 370 ms early in half one and 30 ms late in half
  two. The first kickoff falls outside playback. Final whistles precede the
  final tracked samples by 8.06 s and 6.26 s respectively.
- Across ten substitutions, EventTime minus the incoming player's first
  tracked time ranges from −3.28 s to +2.72 s. The Müller change is +1.92 s.
  A change time requires consecutive samples showing the outgoing player
  leaving and the incoming player joining. If the clip lacks this boundary,
  the log remains seekable without a measured offset. Player selection and
  trails stay with the original identity.

## Metrica Sports Sample Game 1 — testing only

The competition is unidentified. Use these files only for adapter and regression
tests. Exclude them from match analysis, demonstrations and screenshots.

Source and attribution belong to [Metrica Sports](https://github.com/metrica-sports/sample-data).
Review the provider's [usage guidance](https://github.com/metrica-sports/sample-data#legal-stuff).
No explicit raw redistribution grant
was identified. Keep both files and extracts local under ignored data/raw/.
The repository demo requires no downloads.

From the project root on macOS or Linux, use a new destination for the pair.

```sh
rev=e706dd506b360d69d9d123d5b8026e7294b13996
base="https://raw.githubusercontent.com/metrica-sports/sample-data/$rev/data/Sample_Game_1"
dir=data/raw/tracking/game1
mkdir -p data/raw/tracking && mkdir "$dir" && (
  for side in Home Away; do
    curl -fL "$base/Sample_Game_1_RawTrackingData_${side}_Team.csv" -o "$dir/$side.csv" || exit 1
  done
  cd "$dir" && shasum -a 256 -c ../../../tracking-game1.sha256
)
```

After both hashes pass, use the same Python environment as above.

```python
from pathlib import Path
from tracking import load_metrica

root = Path("data/raw/tracking/game1")
for start in (0, 71100, 144700):
    clip = load_metrica(root / "Home.csv", root / "Away.csv", start=start)
    print(len(clip.frames), clip.frames[0].timestamp_us, clip.frames[-1].timestamp_us)
```

Expected counts are 375, 375 and 306. The middle window crosses halftime.
The pair contains 145,006 data rows per side. The adapter skips `start`
data rows (zero-based) and validates up to `limit` rows (default 375).
Seeking later windows scans earlier rows without building their records.
Only selected rows are reconciled. A short final window is valid.

The three header rows identify teams and anonymous player columns. Both
feeds must agree on period, frame, time in seconds and ball position.
Paired NaN values indicate missing coordinates. Present values have unknown
per-sample provenance. Multiply normalized x by 105 and y by 68 to obtain
metres. Within a period a skipped frame or interval over 40 ms sets
`gap_before`. Sample Game 3 uses a different format and is unsupported.
