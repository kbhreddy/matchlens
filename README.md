# MatchLens · Football Intelligence

Follow a player, see how a team creates space and explore the passes that lead to a shot.

[Try the web demo](#match-centre-on-the-web) · [Analyze a clip](#footage-studio) · [Run the V2 command line](#try-a-match-in-under-a-minute)

## Tactical Studio

![Tactical Studio showing both teams on the pitch, a selected player and their speed and distance](docs/showcase/studio.png)

**Who has room to receive the ball?** Pause a replay, select a numbered player and check how far away their nearest opponent is. Step forward to see how quickly that space closes.

## Footage Studio

![Footage Studio showing coloured player outlines and the same positions on a pitch map](docs/showcase/footage.png)

**How does the camera view translate to a team shape?** Choose **Run synthetic demo**, then **Analyze footage**. Pause and compare the players with the pitch map. The gold ring follows measured ball detections. **Show raw detections** reveals exactly what the detector found.

Both screenshots use fictional teams. The web app runs locally on the [development branch](https://github.com/kbhreddy/matchlens/tree/codex/v2.5-tactical-studio). Real footage tracking is experimental. Players can disappear during overlaps, and some camera angles leave the ball or pitch map unavailable.

## MatchLens V2

The stable Python 3.13 command-line tool and library read local StatsBomb Open Data, compare matches and generate shot maps and passing reports. No server or API key is required.

**Competition scope.** MatchLens covers Premier League, La Liga, Bundesliga, Serie A and Ligue 1 matches. The current real event sample covers the Premier League. Tactical Studio supports a Bundesliga replay of Köln vs Bayern München. See the [selection rules](PROJECT_PLAN.md#permanent-competition-scope) and [tracking plan](data/TRACKING.md#bundesliga-demo-priority).

- [Verify the release](RELEASE.md) or [review the architecture](PROJECT_PLAN.md).
- Try the local [Footage studio](#footage-studio) with a synthetic 60-second clip.
- Inspect synthetic [match](examples/match-v1.json), [batch](examples/batch-v1.json), [timeline](examples/timeline-v1.json) and [passing](examples/passing-v1.json) outputs without downloading match data.
- Jump to [single-match export](#export-a-match), [batch comparisons](#compare-local-matches), [shots](#shot-maps-and-cumulative-xg) or [passing](#passing-analysis-and-networks).

## Football events (V2.5 development)

Run the separate fictional event fixture from this development checkout.
Choose a new output filename. The command prints the usual V2 match summary
and writes player and team statistics alongside the supporting event IDs.

```sh
python match_analysis.py --data-dir examples/events-demo --match-id 2 --events-json events-demo.json
```

Northbank player P10 receives a yellow and a second yellow, resulting in one
dismissal. Harbour player P20 receives a straight red. Inspect the counts
without writing a file using Python 3.13 and the standard library.

```python
from football_events import analyze_events
from loader import load_match_with_events

report = analyze_events(*load_match_with_events(2, 27, 2, "examples/events-demo"))
for team in report["teams"]:
    print(team["name"], team["counts"]["dismissals"], team["counts"]["corners_taken"])
```

The single-match `--events-json` option also covers tackles, other defensive
actions, set pieces, fouls, offsides and substitutions. See the [counting rules
and coverage limits](data/EVENTS.md) before comparing players. The [CI workflow](.github/workflows/tests.yml)
runs portable core and headless graphics tests on pushes and pull requests.
Real fixtures stay local. The published V2.0.0 tag predates this feature.

## Tactical Studio preview (V2.5 development)

From a checkout containing `studio/`, run the following in a Python 3.13
virtual environment. The published V2.0.0 tag predates this preview.

```sh
python -m pip install -r requirements-studio.txt
python -m studio
```

For a uv-managed environment, use `uv pip install -r requirements-studio.txt`
instead of the pip command. Install only pygame-ce in this environment because
standard pygame uses the same import name. The CLI and tracking loaders remain
independent of either graphics package.

The resizable window opens paused at frame 0 of the fictional
[tracking demo](data/TRACKING.md). Press **Space** or click **Play** to start.
To open at a particular sample, run `python -m studio --frame 200` (indices 0–374).

### Bundesliga replay

After the [one-time local download](data/TRACKING.md#koln-bayern-setup), open
1. FC Köln vs FC Bayern München from 27 May 2023.

```sh
python -m studio --match koln-bayern
python -m studio --match koln-bayern --half 2 --start 990 --seconds 30
```

The first command starts at kickoff. The second starts 16:30 into the
second half. Select Bayern #25 Thomas Müller and play through his substitution.
The full card shows the shirt number and DFL position code. Hover for the
player's name and club. Studio uses the supplied 25 Hz samples directly.
Each clip lasts up to five minutes within one half. The default is 60 seconds.

### Synchronized Bundesliga events

Install the optional [J03WMX event XML](data/TRACKING.md#koln-bayern-event-feed)
alongside the tracking files. Open the event list on a five-minute clip
with a penalty goal, a yellow card and two substitutions.

```sh
python -m studio --match koln-bayern --half 2 --start 2040 --seconds 300 --events
```

Press **E** or click **Events** to open the list. Choose a row or use ↑ / ↓
and Return to pause at the last sample at or before the logged time. Use
the mouse wheel, Page Up / Page Down or the paging buttons to browse.
Esc, E, Done or a click outside dismisses the list and restores prior playback.
Hover over a timeline diamond for details. Click one to seek, or click a
numbered group to browse nearby events. The centre of the rail still scrubs.

The list shows half-relative event times and DFL frame numbers. Substitution
rows show when the event was logged relative to the observed lineup change
where both are in the clip. No frame is assigned to the early first kickoff.
See the [timing and coverage limits](data/TRACKING.md#koln-bayern-event-feed).
Without `--events`, the verified feed loads automatically when present, with
the list initially closed. The synthetic demo stays separate.

### Fictional demo

![Synthetic replay in MatchLens Tactical Studio](examples/tracking/studio.png)

In Tactical view, click a player to show the track, team and pitch position in metres.
The four-second trail follows the displayed marker. It restarts after missing
samples, recording gaps, period boundaries or a change of identity or provenance.
Seeking rebuilds the trail from source samples. The selection remains active
while a position is missing. No last-known marker is shown.

### Playback Controls

Open the [in-app guide](examples/tracking/playback-controls.png) with **H**,
**?** or the **Playback Controls** button (**Controls** in compact view).
Playback pauses while the guide is open. Close with Done, Esc or a click
outside to restore the prior playback state.

| Action | Keyboard | Mouse |
| --- | --- | --- |
| Play, pause or replay from the end | Space | Centre button |
| Step one sample and pause | Left / Right | Previous / next buttons |
| Return to the start, retaining play or pause | R | Restart |
| Change speed from 0.25× to 2× | − / + | Click the speed to cycle |
| Seek | | Click or drag the timeline |
| Select / clear a track | | Click a player / empty pitch or × |
| Toggle movement trail | T | Trail switch in the player card |
| Browse events in a verified clip | E | Events or numbered group |
| Seek to event and pause | ↑ / ↓ then Return | Event row or diamond |
| Toggle track IDs | L | |
| Switch fan / tactical view | M | Fan or Tactical in the header |
| Open / close guide | H or ? | Playback Controls / Done |
| Close guide or exit Studio | Esc | Done or close window |

**Tactical** opens by default with a guide to the pitch thirds and five lanes.
Select a player to see the sample coordinates. **Fan** simplifies the timing
and coverage display and hides marker labels by default. Use L to toggle them
when there is room. A silhouette and dashes stand in for unavailable player
details. The demo uses fictional colours. Bundesliga colours come from match metadata.
The surround follows each team's side at the start of the period.

During playback the **Interpolation on** badge indicates that the Studio
smooths marker motion between adjacent 40 ms samples (synthetic demo and
Bundesliga). The ball is never blended across a dead-ball stoppage or restart.
Pause, step or scrub to see exact sample positions. The player card always uses source
coordinates. See [timing and interpolation](data/TRACKING.md#playback-timing).

Amber timeline marks indicate missing players above the bar and missing ball
samples below it. Hover for timing details. Available markers dim near gaps
during playback. At a missing sample the marker disappears. A selected
player's full-size card shows the last and next available times within the
period. The [compact layout](examples/tracking/studio-compact.png) keeps
coverage information in the playback dock to leave the pitch clear.

Dragging pauses playback until release. A running clip resumes unless you
seek to the end. The last sample stays visible until you replay or seek.
The Tactical dock reports sample time, frame ID and coverage. Frame 200
has a missing player and frame 304 has a missing ball. Missing markers are
omitted. IDs hide at small scales. Pitch markings follow
[IFAB Law 1](https://www.theifab.com/laws/latest/the-field-of-play/).
The 2 m goal depth is illustrative. Frame examples above refer to the fictional demo.

## Try a match in under a minute

With Python 3.13 installed, run the included fictional fixture. This first command after cloning needs no packages or data downloads.

```sh
git clone --branch v2.0.0 https://github.com/kbhreddy/matchlens.git
cd matchlens
python3 match_analysis.py --data-dir examples/demo --match-id 1
```

On Windows, use `py -3.13` in place of `python3`. Northbank FC wins 2–1 despite generating 0.91 expected goals to Harbour United’s 1.63. The synthetic example illustrates how shot quality and the final score can differ.

![Synthetic match with two shot maps and a cumulative xG chart](examples/shot-report.png)

To reproduce this chart and the passing network, activate a virtual environment as described below and run

```sh
python -m pip install -r requirements-plots.txt
python match_analysis.py --data-dir examples/demo --match-id 1 --shot-report reports/shots --pass-report reports/passing
```

## Run locally

### 1. Create a Python 3.13 environment

Start in the extracted V2 directory or a checkout containing this README. The core has no third-party dependencies.

On macOS or Linux with Python 3.13 installed

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m unittest discover -s tests -v
```

On Windows in PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m unittest discover -s tests -v
```

If shell activation is unavailable, use the environment's Python executable directly. Optional graphics tests skip when their respective packages are unavailable.

### 2. Obtain the data

Raw match files are intentionally excluded from Git. Review the provider's terms and the pinned sources, checksums, and attribution notes in [data/SOURCE.md](data/SOURCE.md) before downloading.

For the default fixture on macOS or Linux, use a new data directory and run

```sh
mkdir -p data/raw/matches/2 data/raw/events
base=https://raw.githubusercontent.com/hudl/open-data/4b73468fc5b0f1950f9f66fada70ad3a4f9327cb/data
curl -fL "$base/matches/2/27.json" -o data/raw/matches/2/27.json
curl -fL "$base/events/3754013.json" -o data/raw/events/3754013.json
```

On Windows in PowerShell

```powershell
New-Item -ItemType Directory -Force -Path data/raw/matches/2, data/raw/events | Out-Null
$sourceRevision = "4b73468fc5b0f1950f9f66fada70ad3a4f9327cb"
$sourceBase = "https://raw.githubusercontent.com/hudl/open-data/$sourceRevision/data"
Invoke-WebRequest -Uri "$sourceBase/matches/2/27.json" -OutFile data/raw/matches/2/27.json
Invoke-WebRequest -Uri "$sourceBase/events/3754013.json" -OutFile data/raw/events/3754013.json
```

Do not commit raw files or credentials. The analyzer reports a missing-file message if the local data has not been downloaded.

### 3. Run the analyzer

```powershell
.\.venv\Scripts\python.exe match_analysis.py
```

The default selection is unchanged. On macOS or Linux, run these commands from the project root. Replace the IDs to select another locally available match.

```sh
python3 match_analysis.py --competition-id 2 --season-id 27 --match-id 3754013
python3 -m unittest discover -s tests -v
```

Use `--data-dir PATH` to select a directory containing `matches/<competition_id>/<season_id>.json` and `events/<match_id>.json`. Errors go to standard error with a nonzero exit status.

### 4. Run the tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests use synthetic events and temporary files. They cover the original calculations, identity handling, input errors, CLI output and warnings.

## Python API

```python
from loader import load_match

result = load_match(competition_id=2, season_id=27, match_id=3754013)
for team in (result.home, result.away):
    print(team.name, team.shots, team.xg, team.missing_xg)
for shot in result.shots:
    print(shot.event_id, shot.team_id, shot.xg)
for warning in result.warnings:
    print(warning)
```

- `loader.py` reads local files. Pass a custom root with `data_dir=...`. Catch `models.MatchDataError` for file, selection or data errors. Only the CLI exits.
- `analysis.analyze_match(match, events)` accepts one decoded StatsBomb match dictionary and its ordered event list. Supply the matching events because the individual events do not establish the match ID.
- `models.py` defines frozen MatchResult, TeamResult and Shot records. Team IDs control aggregation. Shot records retain source order, event ID, period, outcome, xG and optional player ID, minute and location. Missing xG stays None. Always check missing_xg before comparing totals.
- `match_analysis.py` handles command arguments, rounding and printing. The original name-based `summarize_shots(events, team_names)` remains available for V1 callers.

## Export a match

Run from the project root with a new output filename. The CLI still prints the usual report.

```sh
python3 match_analysis.py --export-json match-3754013.json
```

Use `--source-revision REVISION` only when you have verified the inputs. This optional label is caller-supplied and defaults to JSON null. The writer requires an existing parent directory and refuses to replace files. Keep real exports local and review [data provenance](data/SOURCE.md) before sharing.

```python
import json
from pathlib import Path
from export import build_export, validate_export, write_export
from loader import load_match

result = load_match(2, 27, 3754013)
document = build_export(result)
path = Path("analysis.json")
write_export(result, path)
validate_export(json.loads(path.read_text(encoding="utf-8")))
```

### Single-match contract 1.0.0

See the [synthetic example](examples/match-v1.json) and [JSON Schema](schemas/match-1.0.0.schema.json). All keys are required, including nullable ones. Consumers should select the exact schema_version before reading. Breaking changes require a new major version. The current validator rejects unknown versions and extra fields.

- `match` identifies the competition, season and match. Total events include the excluded shootout count.
- `home` and `away` preserve official goals separately from shot goals. Known xG coverage is shots minus missing_xg. When all attempts lack xG, the sum is zero with missing_xg equal to shots.
- `shots` retains source order and excludes period 5. Coordinates use the provider's 120 by 80 grid. Null means unavailable. A measured zero remains numeric. Only the CLI rounds totals.
- `warnings` lists incomplete coverage in home/away order, then any score discrepancy. Use numeric fields for decisions.
- The schema covers document structure. The standard-library validator also checks event uniqueness, team membership, counts, xG sums (relative tolerance 1e-12), and warning consistency. Invalid documents and write failures raise `ExportError`. Internal consistency cannot prove the supplied source revision or detect every omitted event.

## Compare local matches

A single `--match-id` keeps the single-match report and JSON format. Repeat the flag for several games in one season. Use `--fixture` for fully qualified IDs across competitions or seasons. Each fixture supplies its own competition and season. The last two examples use the synthetic test IDs and require corresponding local files.

```sh
python3 match_analysis.py --batch --export-json season.json
python3 match_analysis.py --team-id 22
python3 match_analysis.py --competition-id 7 --season-id 8 --match-id 99 --match-id 100
python3 match_analysis.py --fixture 7:8:99 --fixture 7:8:100 --team-id 1
```

Without explicit fixtures, optional batch discovery (`--batch` or `--team-id`) covers only fixtures in the selected season with local event files. A complete run does not establish full-season coverage. To detect missing downloads, request their IDs explicitly. The single pinned sample yields one match. Use a separate data directory for each provider snapshot.

```python
from batch import MatchKey, analyze_batch
from export import build_batch_export, validate_batch_export

result = analyze_batch([MatchKey(2, 27, 3754013)], team_id=22)
print(result.status, result.totals, result.failures)
document = build_batch_export(result)
validate_batch_export(document)
```

Each competition/season/match key is counted once in sorted order. A team filter retains full matching fixtures and limits the totals to that team. Teams are grouped by competition, season and team ID across home and away appearances. The first selected name is the display label. Totals include zero-shot appearances and sum known xG without intermediate rounding. Check missing_xg and failures before comparing teams.

The [batch schema](schemas/batch-1.0.0.schema.json) has its own batch_schema_version. Each matches entry is a complete single-match document. The validator reconciles totals, filters, unique keys and status. Failures include the fixture key and reason. Only successful matches contribute to totals. A supplied source revision applies to every selected match.

| Status | CLI exit | Meaning |
| --- | --- | --- |
| complete | 0 | All selected fixtures succeeded |
| partial | 3 | Valid reports retained alongside failed inputs |
| failed | 1 | Every attempted fixture failed |
| empty | 1 | No fixtures matched |

Batch JSON is written for all four statuses when requested. Discovery errors and output errors exit 1. Invalid CLI syntax exits 2. Use a new filename for each run.

## Shot maps and cumulative xG

In an active Python 3.13 virtual environment, install the optional plotting libraries and choose a new output directory. The example uses the default fixture. For a different local match, supply the usual competition, season and single match IDs.

```sh
python -m pip install -r requirements-plots.txt
python match_analysis.py --shot-report reports/3754013
python -m unittest discover -s tests -v
```

- **shot-report.png** compares official scores, shots, shots on target and available xG. Both teams attack upward. If any shot starts inside the shooting team's own half, both maps expand to the full pitch. Unlocated shots still count in the totals. A label flags attempts within one provider grid unit of one another.
- **shots.csv** lists event ID, provider index (input position when absent), team, player, period, time, outcome, target classification, source xG, running team xG and source coordinates. Empty fields mean unavailable. CSV values include provider text. Open untrusted inputs as plain text.
- **timeline.json** uses timeline_schema_version 1.0.0. It contains per-team coverage, match IDs, warnings and shot rows. The original match and batch export schemas are unchanged.

Shots sort by period, minute, second and event index. A missing second sorts at the start of its minute. If any minute is missing, the entire timeline uses period and event order. The chart extends periods for observed stoppage-time attempts. It does not estimate the actual final whistle. The cumulative step increases only for known xG. Hollow symbols flag missing xG. Marker area increases with xG within each shape. Goal stars have a larger minimum size. A zero xG total with missing attempts means no measured xG was added.

The optional report is single-match only. You can combine it with --export-json. For table-only workflows, use the standard library API with an existing empty directory.

```python
from pathlib import Path
from loader import load_match
from shots import timeline, write_tables

data = timeline(load_match(2, 27, 3754013))
folder = Path("reports/tables")
folder.mkdir(parents=True)
write_tables(data, folder)
```

## Passing analysis and networks

Run these single-match examples from the project root. Use the same selection flags as the shot report. The first command needs only Python. The second uses the optional plotting environment described above.

```sh
python match_analysis.py --pass-json passes.json
python match_analysis.py --pass-report reports/3754013-passing
```

The report directory contains passing.png and passing.json. Both options require new destinations. The usual match summary and existing JSON formats are unchanged.

```python
from loader import load_match_with_events
from passing import analyze_passes

match, events = load_match_with_events(2, 27, 3754013)
report = analyze_passes(match, events)
for team in report["teams"]:
    print(team["name"], team["denominator"], team["accuracy"])
    print(team["edges"][:3])
```

### Reading passing version 1.0.0

- The passes array preserves source order and event IDs. All Pass events in periods 1–4 count, including restarts. A missing outcome key inside a valid pass object means completion under the [StatsBomb Open Data specification, page 28](https://raw.githubusercontent.com/statsbomb/open-data/master/doc/StatsBomb%20Open%20Data%20Specification%20v1.1.pdf#page=28). Incomplete, Out, Pass Offside and Injury Clearance count as unsuccessful. Explicit null, Unknown and unfamiliar outcomes have completed set to null.
- Team and player accuracy is completed divided by known outcomes, stored as a fraction or null for zero known outcomes. Attempts include unknowns. Player summaries count passes sent. Unattributed attempts stay in team totals. A player who only receives confirmed passes can have zero attempts.
- A network edge counts confirmed passes from sender to recipient within a team, requiring two distinct valid IDs. Intended recipients on failed passes create no links. Sum of edge weights equals network_passes. Trace a connection through passes using team_id, player_id, recipient_id and completed.
- Pitch lines connect recorded start and end points. They do not reconstruct ball trajectories. Missing or out-of-grid coordinates count as unmapped and affect only the map. Network links do not require coordinates.
- Each matrix shows the eight most involved players by combined linked passes sent and received, breaking ties by ID. Read from row to column. Labels use shortened provider names. Colors scale per team. The heading counts all linked passes, including players outside the displayed subset. JSON includes the full directed network. Match-wide links do not establish a formation or continuous player positions.

## Metric definitions and limitations

- **xG:** the source model's estimated scoring probability for a shot. Team xG is the sum of available per-shot values, displayed to two decimal places. Missing values are reported separately.
- **Interpretation:** total xG is not a win probability or proof that a team deserved to win. Multiple shots in a rebound sequence also require context when interpreting the sum.
- **Official score vs shot goals:** own goals and data inconsistencies can create differences; a mismatch needs investigation.
- **Shots on target:** following the [StatsBomb glossary](https://stats-portal.statsbomb.com/glossary), Goal, Saved and Saved To Post count. Blocked, Off T, Post, Wayward and Saved Off Target do not. Unknown outcomes are unclassified and reported separately. Shootouts remain excluded.
- **Validation:** the engine rejects duplicate shot IDs, unknown shooting teams, invalid periods and xG outside [0, 1]. It checks fields used by the analysis, not the full provider schema.
- **Heatmaps:** a future event-location heatmap would show recorded actions, not continuous player movement.

## Data attribution

Match data source: **Hudl StatsBomb Open Data** — [official repository](https://github.com/hudl/open-data).

The data has its own [user agreement](https://github.com/hudl/open-data/blob/master/LICENSE.pdf); it is not covered by any license for this project's code. See [data/SOURCE.md](data/SOURCE.md) for the recorded terms and unresolved questions. Published analysis must include the required StatsBomb attribution and official logo. Raw data is not redistributed in this repository.

## Next milestones

See [ROADMAP.md](ROADMAP.md) for the V2 sequence. See [release verification](RELEASE.md) for the tested scope and remaining publication decisions.

## Local database and API

Batch 5A adds a SQLite import of the analysis and a read-only REST API. Both
run on your machine only. From the project root with Python 3.13:

```sh
python -m pip install -r requirements-api.txt
python -m database import-demo     # synthetic data, no downloads
python -m api                      # http://127.0.0.1:8000/docs
```

In a uv-managed environment use `uv pip install -r requirements-api.txt`.
`python -m database import-local` adds every match found under `data/raw/`
(StatsBomb event files and the Köln–Bayern tracking set). `status` prints the
schema version and row counts. Imports are safe to repeat: an unchanged input
writes nothing and a changed one replaces that match in one transaction.

Schema 3 adds match-specific nicknames. Stop the old API, run
`python -m database init` to upgrade an existing database or run
`python -m database import-local` to upgrade and refresh real fixtures,
then restart the API. [Optional lineup files](data/SOURCE.md#optional-match-lineups)
add provider nicknames and missing shirt numbers for starters and used
substitutes. The importer checks team and player IDs. It leaves disputed
numbers unknown and keeps the recorded name. Removing a lineup file and
reimporting returns that match to event-only labels.

The database is `data/local/matchlens.db` (git-ignored). Override it with
`MATCHLENS_DB` or `--db`, and the raw data folder with `MATCHLENS_DATA_DIR`.
Treat a database holding real matches like the raw files: do not commit,
upload or share it.

Endpoints sit under `/api/v1`: `health`, `competitions`, `seasons`, `matches`,
`matches/{id}` with `stats`, `events`, `lineups`, `passing` and `tracking`, `teams` and
`players`. `/docs` documents parameters and response models. Its page loads
the Swagger UI assets from a public CDN, so it needs a connection to render.

- **Null means unknown.** Match `event_coverage` decides whether an absent
  count is 0 (`bounded`) or null (`partial`, `unavailable`, `not_imported`).
- **Tracking** windows are 1–60 seconds, read from the source files. The
  `replay` field is the [web replay contract](web_replay.py) unchanged.
  Player `source_ref` in lineups matches `trackId` for DFL data.
- **IDs** are local database keys. Use `source` and `source_ref` for identity
  across databases.

Development checks use `requirements-dev.txt`: `ruff check`, `pyright` and
`python -m unittest discover -s tests`.

## Footage studio

Use the [web setup](#match-centre-on-the-web) and install the video dependencies
in the API environment before starting it. From the project root run

```sh
python -m pip install -r requirements-api.txt -r requirements-video.txt
python -m api
```

Open [Footage studio](http://127.0.0.1:3000/footage) and choose **Run synthetic
demo** for a local end-to-end check. The fictional video is generated from
scratch and passes through the same decoder. No account or API key is needed.

For a real clip, drop an authorized MP4 or MOV on the upload area. The
browser previews compatible files locally. Select a verified fixture and
a start time from 0 to 600 whole seconds, then confirm the match and your
permission to process it. Choose **Upload and analyze** for a silent preview
and synchronized detections. For preview alone, turn off **Analyze after
upload**. The original file stays unchanged. A missing model disables
automatic analysis. The local preview can still work if your browser cannot
play the original.

To try any other soccer clip you are permitted to process, choose
**Unverified clip (tracking preview only)**. It skips the fixture lookup, shows
neutral HOME and AWAY names with an Unverified badge, and never assigns club
labels. It names no league or season and is not evidence about any match.

A small preflight request checks eligibility, local model availability when
needed and worker availability before the file transfers. The upload repeats
these checks. The catalogue combines local database entries and reviewed
league fixtures. For example, the [league listing](https://www.premierleague.com/en/news/4803750/how-to-watch-follow-man-utd-v-forest)
and [match report](https://www.skysports.com/football/man-utd-vs-n-forest/report/559611)
verify the Manchester United v Nottingham Forest fixture on 27 December 2026.
This metadata supplies no footage, permissions, tracking or event data.
Cup matches are excluded. API-Football is optional for other fixtures.

### Computer vision review

Once a preview loads, choose **Analyze footage**. The fictional demo uses
OpenCV to locate the drawn shirts and ball in the decoded pixels. It needs
no weights. Uploaded files use a different detector. Install the
[OpenCV Zoo YOLOX 2022nov model](https://github.com/opencv/opencv_zoo/tree/main/models/object_detection_yolox)
once on the API machine for upload analysis. From the project root run

```sh
mkdir -p data/local/models
curl -fL https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/object_detection_yolox/object_detection_yolox_2022nov.onnx -o data/local/models/yolox.onnx
```

The worker checks the SHA-256 digest in `api/detection.py` before loading
weights. Model files stay outside Git. Only the local silent preview and its
source timestamps enter the vision worker. A run processes every frame and
may take several minutes. **Cancel analysis** keeps the preview. A ten-minute
timeout frees the worker for another job. Analysis expires with the preview.

- Toggle **Overlay** or seek to check the video and pitch map together.
  Choose **Enter fullscreen** or press **F** with the player focused to
  expand the picture, overlay and controls together. On browsers that
  decline fullscreen, the player fills the window. Press **Escape** or
  choose **Exit fullscreen** to return. With the video focused, Space
  pauses or plays and the left and right arrows skip five seconds.
  The default view filters appearances shorter than 90 ms or three
  observations. Each measured player gets a thin ring at the feet
  of the detection box. The ring is not a calibrated ground position, and a
  partly hidden player's ring can sit on the player in front. Choose **Show raw
  detections** to inspect every observation as its measured box.
  Only measured players appear, including separately flagged weak detections
  supported by observations on both sides. Missing players and balls stay
  blank. A thin gold ring surrounds a detected ball. Scores measure detector
  confidence or visual fit. They do not tell you how often the system
  is correct.
- The map estimates foot positions on a nominal 105 × 68 m pitch. It needs
  a wide view showing both touchlines, both penalty areas, halfway and
  the centre circle. Expect missing calibration on tighter broadcast shots.
  Ball height is unknown, so the ball appears only on the source image.
- Select a player or choose a visible track. Review a possible shirt reading,
  check the time range in preview milliseconds and choose **Confirm shirt**.
  A correction covers one uninterrupted appearance and clears on reload.
  Track IDs are temporary. A sustained change of shirt can start a new ID.
  MatchLens groups shirts in CIELAB and leaves ambiguous readings unassigned.
  The video and map use cyan for Kit A, pink for Kit B, amber for a supported
  goalkeeper and slate for officials or uncertain players. These
  colours stay fixed even when both kits are dark.
- MatchLens checks paired three-letter scoreboard tiles against the chosen
  fixture and compares their colours with both observed shirts. The team
  labels need clear colour evidence. If the scoreboard is unsupported or
  the evidence conflicts, expect generic labels. The optional provider
  lookup below can supply additional colour evidence. The rings
  carry the team colour. Labels mark **GK**, **REF**, **?** when the shirt is
  unsure, a confirmed shirt number and the selected player. The raw view
  labels every box. Crowded labels stack instead of hiding. Ring positions use
  neighbouring frames for stability.
  The map, shirt review and coverage use observations only.
  Similar kits, officials, grass-coloured shirts, small objects, camera
  changes and occlusion can cause errors. Completed previews keep their
  original analysis. Upload again to apply a changed detector.

See the [6B.2 tracking examples and verification limits](docs/VISUAL-STANDARD.md#6b2-player-tracking).
For the synthetic benchmark, run the following in an activated Python
environment. This uses a fresh temporary directory for the fictional video.

```sh
job=$(mktemp -d)
python -m api.demo_video "$job"
python -m api.video_worker "$job" 0
python -m api.vision_worker "$job" demo
PYTHONPATH=. python tests/vision_metrics.py "$job/vision.json"
```

To compare the installed upload model on the same fictional pixels, run
`python -m api.vision_worker "$job" broadcast` and repeat the scoring command.
Remove the temporary benchmark directory when done. These manual benchmark
files are independent of the automatic preview expiry. See the
[handoff](HANDOFF.md) for the separate broadcast trial and measured limits.

For a separate offline detector comparison, use a disposable environment
with `rfdetr==1.14.2`, `torch==2.16.0`, `torchvision==0.29.2` and
`opencv-python-headless==4.14.0.94`. The benchmark accepts only the pinned
[RF-DETR Medium COCO weights](https://rfdetr.roboflow.com/latest/learn/pretrained/)
and uses MPS when available. Keep weights and any raw output in ignored
`reports/`. Use the same prepared preview for both commands. The first
uses the normal video environment and the second uses the isolated one.
The ball count measures frames with raw proposals, including false positives.
Ball accuracy requires independent labels.

```sh
PYTHONPATH=. .venv/bin/python tests/benchmark_rfdetr.py "$job"
python tests/benchmark_rfdetr.py "$job" --weights reports/rf-detr-medium.pth
```

**Optional: RF-DETR Medium for people.** YOLOX is the default. The same
disposable environment can detect players, officials and keepers with
RF-DETR Medium while YOLOX still supplies every ball observation. Add
`numpy`, `scipy`, `Pillow` and `av` at the versions in
`requirements-video.txt`, put the pinned Medium weights at
`data/local/models/rf-detr-medium.pth`, then start the API with

```sh
MATCHLENS_PLAYER_DETECTOR=rfdetr \
MATCHLENS_VISION_PYTHON=/path/to/rf-env/bin/python python -m api
```

To keep this choice on one machine, put the same `KEY=value` lines in
`data/local/detector.env` (ignored by Git). `python -m api` reads it only when
`MATCHLENS_PLAYER_DETECTOR` is unset. Write one plain `KEY=value` per line,
without `export` or a trailing backslash. RF-DETR needs the
`MATCHLENS_VISION_PYTHON` line and existing weights, otherwise YOLOX is used.

`MATCHLENS_RFDETR_WEIGHTS` overrides the weights path. A missing package or
wrong file fails the analysis; it never falls back silently. Only the Medium
model is used (Apache-2.0). The PML 1.0 sizes need `rfdetr[plus]`, which
MatchLens does not use. To time the combination, pass `--split` to the
benchmark above.

**Checking a private broadcast.** Frame coverage counts analyzed samples
with any detection, ball observation or mapped person. A referee may count
as a person. To check accuracy, label frames independently of the overlay.
Keep both files under ignored `reports/`. The local vision response and
label document must use the same `width`, `height` and `time_base`. In the
label document use a nonempty `frames` array of objects like
`{"pts":240,"players":[[410,181],[562,371]],"ball":[505,300]}`.
Use the source tick shown in the viewer and centres in preview pixels.
Include keepers, exclude officials and use null when the ball is absent.
Skip uncertain frames. Run
`python tests/score_broadcast.py reports/observations.json reports/labels.json`.
Greedy nearest one-to-one matching uses 16 px for people and 6 px for the ball.
The script measures agreement on labelled images only. Compare the same
resolution and check that the two files refer to the same clip.

### Optional API-Football lookup

Use a local fixture or set `API_FOOTBALL_KEY` in the **Python server environment**
and restart FastAPI. In macOS zsh the following prompts without echoing the key
or saving it in shell history. Stop the existing API first.

```sh
read -rs 'API_FOOTBALL_KEY?API-Football key: '
API_FOOTBALL_KEY="$API_FOOTBALL_KEY" python -m api
unset API_FOOTBALL_KEY
```

Expand **Find a match via API-Football** and enter its numeric fixture ID.
The [v3 fixture lookup](https://www.api-football.com/documentation-v3)
and an optional [lineup colour request](https://www.api-football.com/news/post/uefa-champions-league-20262027-sports-data-explained-with-api-football)
send the ID and the server's authentication header. MatchLens matches
outfield shirt colours by team ID. Missing lineups do not block local
analysis. MatchLens accepts finished league matches from the
five supported competitions. The API key stays out of the frontend. Never
paste credentials into chat or commit them. No video, filename or frame data
goes to the provider. Provider data does not supply movement or video rights.

### Local processing limits

The single-process API runs one background job at a time. Use a trusted file
up to 1 GiB with one H.264, HEVC or MPEG-4 video track. Source dimensions
are limited to 4096 per side and 4096 × 3072 pixels in total. The decoder
selects up to 3600 frames in a half-open 60-second window, ending early for
shorter clips. The silent H.264 preview has a longest edge of at most 1280
pixels. It uses CRF 18 with a 15 Mb/s rate limit and 15 Mb buffer to retain
moving detail within the file budget. The decoder trims stable dark horizontal borders around an apparent
16:9 picture when there is sufficient evidence. It retries with the entire
frame if later frames contradict the crop. The report names the removed
rows in source coordinates before rotation. This heuristic can miss borders.
Uploads time out after four minutes. Decode has eight minutes including
retry, with a 300-second CPU budget and 128 MiB output file limit on macOS
and Linux, subject to lower system limits. It rejects unsupported formats, timing and
geometry rather than guessing. This is a local prototype for trusted inputs.

The report shows timestamps in source ticks. Multiply a tick value by the
time base to get seconds. Gaps flag intervals over 1.5 times the median,
except short ones (50 ms or less) that repeat throughout the recording.
Processing time and peak memory describe the decode worker alone. The
preview starts at zero and retains relative presentation times. The API
checks every encoded timestamp against the selected frames.

The original file stays untouched. Temporary source copies are removed after
processing. The six latest successful previews and their frame timing files
expire after an hour, on deletion or normal API shutdown. A forced process
kill can leave temporary files behind. Jobs are local to the running process.
The database API at `/api/v1` remains read-only. The separate `/api/footage`
routes support import, analysis, polling, playback and deletion. Run
`node tests/footage.js` from `web/` with both services running for a browser
check. Tactical reconstruction and video export remain future work.

## Offline browser preview

Run `python web_preview.py` with Python 3.13 from the project root and open
`reports/web/index.html` in a browser. Use Play, Pause or Replay and drag
the slider or use its arrow keys to inspect individual samples. This proof
uses only the bundled 105 × 68 m single-period synthetic demo. It needs no
server or package installation. The generated file stays outside Git.

[Replay contract](web_replay.py) version 1 maps a validated sequence to
ordered frames, period-local microseconds and top-left pitch metres (right
and down). Missing coordinates stay null. A false ball alive flag indicates
stopped play and null means unknown. The demo uses a pale gold ball for
unknown play status, white for live and a hollow ring for stopped play. Keep clip gaps and period boundaries
explicit when adding streaming. The browser demo uses measured sample times
without blending. It does not implement desktop event overlays, real-data
playback or video processing. Track and team IDs can identify records.
Do not publish payloads from private sources.

See [shared contributor workflow](AGENTS.md) for checkpoint and review steps.

## Match centre on the web

Use Python 3.13 with the [local API](#local-database-and-api), Node 24+
and npm. From the repository root, start the synthetic catalogue in one
terminal. Use the existing local database if it already has fixtures.

```sh
python -m pip install -r requirements-api.txt
python -m database import-demo
python -m api
```

In a second terminal run the frontend.

```sh
cd web
npm ci
npm test
npm run build
npm start
```

Open [MatchLens](http://127.0.0.1:3000). Search by team or filter by
competition and season. On a phone swipe the fixture list horizontally.
The score is the final result. Matches with imported events have Overview,
Stats, Players, Passing and Shots views. In Passing, arrows run from passer
to recipient. Choose a team, half or minute range and the minimum passes
per connection. The default aims for up to 22 arrows and keeps ties at the
strongest weight. Lower the minimum to reveal more links. Select a player
to isolate outgoing (solid) and incoming (dashed) passes. The pitch counts
only visible arrows. The player panel includes every recorded connection
within the chosen time range. Clear selection or press Escape to return.
Use `/?match=<local-id>&view=passing` to open a specific network.
A node sits at the player's mean open-play pass start (three
or more), which is neither a tracked position nor a formation. Dashes mean
unknown. The Köln–Bayern fixture has tracking but no full-match events, so
those views say so. Select **Open Studio** on a tracking fixture
or open [Studio](http://127.0.0.1:3000/#studio) with the local Bundesliga
fixture imported. Use H1 or H2 and enter a time relative to the first sample
of that half. Arrow keys on the timeline step one sample. Escape closes the
expanded view. Click a marker or choose a player to see movement and a
2.5-second trail. The Numbers toggle hides labels. When players crowd together,
shirt badges separate and leader lines point back to their tracked positions.
Turn Numbers off to inspect the positions alone. During playback, the web
view blends matching observations between consecutive samples up to 40 ms
apart. It never blends through gaps, substitutions or a held ball restart.
Pausing and stepping show recorded samples. Statistics always use samples.

Playback fetches 30-second windows. Event cards cover supported actions in
the current window. An event seeks its aligned sample. During a stoppage,
a separate restart button jumps to the first live sample when present in
that window. The ring shows the recorded restart spot. A held ball indicates
a source stoppage. Missing samples stay missing. Statistics reset on gaps,
window boundaries and track changes. Speed estimates use displacement over
about half a second. Distance sums successive positions. These are local
estimates and include measurement noise.

The optional local acceptance check `node tests/bundesliga.js` runs from web
with both services, Chrome and the local Köln–Bayern dataset available. It
writes screenshots to ignored reports/5c. Never publish them with raw data.

With both services running, run `npm run smoke` from web with Google Chrome
installed and the synthetic demo imported. For development use `npm run dev`
in place of `npm start`. Stop both servers with Ctrl+C in their terminals.
Next.js and FastAPI bind to loopback. The same-origin read-only gateway
does not require CORS. This local tool has no user authentication. Keep it
off public networks and keep captured screens and real responses private.
