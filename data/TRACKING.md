# MatchLens tracking data

Batch 1 provides a Python 3.13 standard-library API. Run from the project root.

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

Both loaders return a validated, immutable TrackingSequence. Call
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
  Ball height, when available, is in metres. Neither loader fills gaps.

## Playback timing

`tracking.playback.Playback` uses an elapsed clip clock in integer microseconds.
The first sample is at clip time zero, even if its source time is nonzero.
The playhead advances from a monotonic anchor at the selected speed. Binary
search selects the latest sample at or before the playhead. The final sample
ends playback (14.96 s in the demo). Rendering frequency affects how many
samples are displayed. It does not determine elapsed clip time.

Within each period the playback engine selects unmodified source samples.
The Studio alone interpolates synthetic players and the synthetic ball
while playing. For two positions no more than 40 ms apart, it draws a
straight line using the elapsed fraction of the interval. The same
display position is used for hit testing and the tip of the trail.
This visual transition supplies no evidence about a real trajectory.
The sample time and card values always refer to the preceding or exact
source sample. Pausing, stepping or dragging shows exact positions.

Interpolation stops at period boundaries, explicit gaps, missing positions,
non-synthetic observations, longer intervals and changes to track, player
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
Both verified fixtures are Bundesliga matchday 34, 2022/23. The position files
are planned inputs. Batch 1 cannot load DFL XML yet.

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
