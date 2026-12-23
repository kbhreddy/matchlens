# MatchLens V2.5 development handoff

## Batch completion workflow

For every approved batch, run tests and request independent code review by
a different model. Resolve material findings, add regression tests and
recheck the fixes before local finalization. Record the result here, then
open the runnable feature or readable report on the development Mac and
verify launch. Follow the local master prompt for privacy and publication.
The [footage-to-video goal](ROADMAP.md#footage-to-tactical-video) is planned
for V3 and V4. V2.5 still uses structured tracking.

## Batch 4G — shared workflow and browser preparation

Codex reads AGENTS.md and Claude Code imports it via CLAUDE.md. Use one
integration lead and save branch-specific Handshake notes at milestones.
A switch is manual. Inspect dirty files and stop the previous lead first.

Run `python web_preview.py` and open `reports/web/index.html`. This offline
proof renders 375 synthetic samples with the Studio palette. The desktop
renderer and tracking pipeline remain unchanged. There is no web server
dependency or real match input. The next proposed web step is a read-only
API backed by repeatable SQLite imports, pending scope approval.

Independent review found no blocker. Unknown teams now have a neutral
colour and unknown play status has a gold ball. Checked 158 tests, five
local fixtures with plots, Chrome playback, pause, seek and replay, and
desktop and phone layouts. Rechecked the five web tests and the standalone
HTML after the colour change. Safari and live cross-provider takeover
remain untested. No public deployment or hosted CI run.

## Batch 4F follow-up — realistic ball motion and restarts

Approved choices: blend real samples, mark restart spots, show height.

- **Live motion:** Studio blends players and the ball between consecutive
  real 40 ms samples while playing (previously synthetic only). Over the
  first 60 s at 120 Hz, the ball stays still on only 12 of 7,195 display
  frames, where it was held for several refreshes per sample before. The
  ball never blends when either sample is dead, so restart jumps stay jumps.
  The badge reads "Bundesliga / Interpolation on" while playing.
- **Height:** loader keeps DFL Z as `BallObservation.height`. Above 0.3 m the
  ball lifts off a ground shadow (lift capped at 3 m). Throw-ins show the ball
  at about 2 m in the thrower's hands.
- **Restarts (`studio/restarts.py`):** during a stoppage, a dashed ring marks
  the recorded spot from the first live sample. A type and taker shirt appear
  only when a DFL restart event's player is recorded within 3 m of the spot,
  from 2 s before to 8 s after the live sample. The source can mark the ball
  live before the logged throw. Otherwise it reads "Restart". Full match: all
  52 ThrowIn events, 10 corners, 13 goal kicks, 19 free kicks, 2 kickoffs and
  1 penalty matched. 4 remain "Restart".
- **Not done:** no estimated path from the held spot to the restart spot.
  Stoppages split across a clip edge show no marker.
- **Independent review:** Sonnet 5.5 reviewed 2eca590..cb2dc74, and Fable 5.2
  reviewed 8cd3808 (Sonnet wrote that commit). No critical findings. Fixed:
  - Restart type and taker now need the event's player at the spot. Before,
    any nearby event or the nearest player of either team could set them.
  - The restart cache compares objects, not recycled `id()`.
  - A dead ball is not lifted.
  - Z parse errors raise `TrackingError`.
  - Validation rejects a non-boolean `alive`.
  - Fan mode keeps "All players tracked" during stoppages.
  - Status-text, window-boundary and marker-position tests were added.
- 153 tests pass. Check:
  `.venv/bin/python -m studio --match koln-bayern --half 1 --start 0 --seconds 30 --frame 380`
  (throw-in stoppage), then press Space.

## Batch 4F complete locally — tracking integrity audit

Programmatic audit of both halves (all 145,967 Köln–Bayern samples). Raw XML
and loader output match exactly (690,000 sampled values, no mismatches). No
missing ball or player samples, no player teleports, no timing gaps.

- **Ball "freezes":** source limitation plus a defect. The DFL ball has a
  `BallStatus` flag. All 103 dead-ball periods (41 + 62) hold one position for
  the whole stoppage, then the source jumps to the restart spot (60 of 101
  jumps exceed 5 m, up to 53 m after a goal). The loader discarded the flag,
  so holds and jumps looked like bugs. Not fabricated data: positions unchanged.
- **Ball "disappears":** not reproduced. The ball is up to 2.8 m outside the
  pitch while out of play, inside the 4 m surround, so it still draws.
- **Player clusters:** legitimate. 324 of 337 sustained (≥1 s) same-team
  clusters under 1 m, and all 57 frozen-position runs (≥2 s), lie inside
  dead-ball periods (huddles, walls, celebrations, set pieces).
- **Fix:** `BallObservation.alive` carries the source flag (None when absent,
  error on unknown values). Both modes draw a dead ball as a hollow ring and
  say "Ball dead (held)" (Tactical) or "Ball out of play" (Fan).
- **Limits:** the source has no ball positions during stoppages, so restart
  jumps remain. Event type labels for corners/free kicks were not used to
  re-time them. Audit scripts were temporary and are not committed.
- 145 tests pass (3 new). Opened Studio at the first dead ball:
  `.venv/bin/python -m studio --match koln-bayern --half 1 --start 0 --seconds 30`.

## Batch 4E complete locally — synchronized Bundesliga events

Open the [event list](README.md#synchronized-bundesliga-events) with the
three pinned J03WMX files installed under ignored `data/raw/tracking/`.

```sh
.venv/bin/python -m studio --match koln-bayern --half 2 --start 2040 --seconds 300 --events
```

Press E or use Events. Click a row or diamond to pause at the source sample
at or before the DFL log time. Numbered groups open the list. The default
demo and Studio without event XML retain the original controls. Read
[alignment and limits](data/TRACKING.md#koln-bayern-event-feed) before
expanding coverage. The event adapter has no graphics dependency. The
position adapter, playback clock, trails and V2 contracts are unchanged.

Checked 21 windows across both halves. Of 388 supported entries, 387 had
a frame within 40 ms at or before the logged time. The first kickoff predates
tracking and has no seek target. Checked all ten observed substitution
boundaries. The UI shows log offsets only when the change is visible in the
clip. The gap between the log and the physical action remains uncertain.

Independent model review approved the final changes after the signed kickoff
time and frame-selection wording were clarified. A separate UI review used
only synthetic mockups. Nearby markers now group, and compact text and
substitution offsets are easier to read. Checked compact, desktop and 2×
rendering locally. All 142 tests passed with the optional local files and
the five-fixture release check passed with plots. In a portable copy, 95
core tests passed with 47 skips and 136 graphics tests passed with six
local skips. Hosted CI awaits an approved push.

## Batch 4D complete locally — football events and CI

Run the [fictional event demo](README.md#football-events-v25-development)
with `.venv/bin/python match_analysis.py --data-dir examples/events-demo --match-id 2 --events-json events-demo.json`.
Use a new filename. Read [event coverage and counting rules](data/EVENTS.md).
The report uses the existing loader snapshot and has an independent version.
V2 defaults and schemas, the Liquid Glass UI and tracking playback are unchanged.

Independent review approved the corrections to shootout exclusion, incomplete
halves, linked sanctions and offside attribution. Direct kickoff shots and
interception passes now have explicit coverage. The latter are separate
from standalone interception attempts.

Verified 131 local tests and `.venv/bin/python verify_release.py --plots` on
five checksum-pinned Premier League matches. The verifier compares per-event
credits and team and player totals with numeric source codes. In a copy without
raw files, 90 core tests passed with 41 skips and 127 graphics tests passed
with four local checks skipped. The [workflow](.github/workflows/tests.yml)
test commands passed locally on macOS. Hosted Ubuntu execution awaits an approved
push. Keep both Git identities on the verified GitHub no-reply address.

## Batch 4C complete — Bundesliga replay

Run `.venv/bin/python -m studio --match koln-bayern` from the project root.
The [DFL/IDSSE setup](data/TRACKING.md#koln-bayern-setup) is already installed
locally. Keep XML and real-match screenshots out of Git. The public default
remains the fictional demo. Metrica stays test-only.

Try `--half 2 --start 990 --seconds 30` with the match command to inspect
the #25 to #22 change. Selection stays with the original person. A replacement
starts a separate trail. Studio displays half-relative time and DFL frame IDs.
The adapter reads bounded clips of up to five minutes from the pinned release.
Only synthetic playback interpolates. Player cards use provider names, numbers
and role codes. No player photos or inferred live roles.

Verified all 145,967 frames in bounded windows and checked macOS Retina
selection, play, pause, Fan mode and off-screen layouts. See
`tests/test_idsse.py` for portable and optional local checks.

## Batch 4B complete — desktop redesign

The [design brief](docs/CLAUDE-UI-BRIEF.md) has been implemented and reviewed.
Run `.venv/bin/python -m studio --frame 180`. Press M for Fan or Tactical,
H for Playback Controls, and Space to play. Check the [player card](examples/tracking/studio.png),
[compact layout](examples/tracking/studio-compact.png) and [guide](examples/tracking/playback-controls.png).

The Studio uses pygame-ce's high-DPI window, cached tinted panels and system
fonts. Layout converts mouse points to device pixels. Tracking records and
the playback engine remain unchanged. Read the [display interpolation rules](data/TRACKING.md#playback-timing)
before adapting the renderer to a new source. Only synthetic samples are
eligible for smoothing. Batch 4C adds verified profiles for one fixture.

Verified on macOS with native Retina playback and compact resizing. Run
`.venv/bin/python -m unittest discover -s tests` for regressions. Windows
and Linux remain unverified.

## Batch 4A — player interaction

Run `.venv/bin/python -m studio --frame 180`. Click N05 to inspect its
track, team and coordinates. Press T for the four-second trail and H for the
[Playback Controls](README.md#playback-controls). Check H07 at frames
199–215 and the ball at 304. The trail logic in tracking/trails.py uses
contiguous time-bounded samples. Selection survives missing positions.
Layout in studio/controls.py supplies the same projection to hit testing
and rendering. The guide pauses replay and restores the prior state.

## Batch 3 complete — animated playback and controls

Run `python -m studio` and press Space. See the [control table](README.md#tactical-studio-preview-v25-development)
and [timing conventions](data/TRACKING.md#playback-timing). The clock lives
in tracking/playback.py. Input and hitboxes live in studio/controls.py.
Use `python -m unittest discover -s tests -p test_playback.py` for clock tests.

## Batch 2 — pitch renderer

See the [Studio setup](README.md#tactical-studio-preview-v25-development).
Run `python -m studio` with pygame-ce installed. Use `--frame 200` or
`--frame 304` to inspect missing observations. The renderer accepts only
two-team synthetic sequences. L toggles track IDs and Esc exits.

The cached field and markers share a uniform projection in studio/pitch.py.
Resize the native window and inspect both compact and full layouts. Run the
Studio checks with `python -m unittest discover -s tests -p test_studio.py`.

## Batch 1 complete — tracking foundation

The [V2 release](https://github.com/kbhreddy/matchlens/releases/tag/v2.0.0)
remains the event analytics baseline. Its CLI, exports and optional reports
are unchanged. The separate tracking package now loads immutable sequences
from synthetic JSON and paired Metrica CSVs without third-party dependencies.

See [tracking conventions and checks](data/TRACKING.md) for the data contract,
source attribution, optional local files and clip examples.

```sh
python -c "from tracking import load_synthetic; s = load_synthetic('examples/tracking/demo.json'); print(s.source, len(s.frames))"
python -m unittest discover -s tests
python match_analysis.py --data-dir examples/demo --match-id 1
```

The [V2 release checks](RELEASE.md) use five additional local event fixtures.

## Permanent scope and demo priority

Apply the [Big Five selection rules](PROJECT_PLAN.md#permanent-competition-scope)
to every future batch. Use synthetic data for the initial renderer. Metrica
is test-only, including local use. For the first real demo, prioritize
[Bundesliga tracking](data/TRACKING.md#bundesliga-demo-priority) from Köln
versus Bayern. Verify the DFL metadata and position file belong to the same
match before rendering. The pinned adapter is in tracking/idsse.py.

## Next milestone

Read the local V2.5 master prompt and [expanded roadmap](ROADMAP.md#match-events-and-engineering-skills).
Batch 5 requires approval. Profile bounded clip loading and replay, including
the event panel and dense timelines. Check layouts, playback, the synthetic
demo and release documentation. Use Medium for routine profiling and tests.
Keep public release separate. SQL with SQLite, FastAPI, Docker and PostgreSQL
follow as separate engineering milestones.
