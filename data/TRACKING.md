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

## Synthetic JSON 1.0.0

The compact format is dedicated to fictional fixtures. Required fields are
`tracking_version` ("1.0.0"), `source` ("synthetic"), `sequence_id`,
`pitch_m` ([length, width]), `teams` (unique strings), `tracks` (track ID to
team ID or null), `sample_rate_hz` (positive number or null) and `frames`.
Each frame contains `frame_id`, `timestamp_us`, `period` (starting at 1 or
later), `gap_before` (boolean), `players` (every track keyed by ID) and `ball`.
Player and ball values are [x, y] or null. Use separate adapters for measured data.

## Optional local Metrica Sports Sample Game 1

Source and attribution belong to [Metrica Sports](https://github.com/metrica-sports/sample-data).
Review the provider's [usage guidance](https://github.com/metrica-sports/sample-data#legal-stuff).
Credit Metrica Sports for public use. No explicit raw redistribution grant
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
