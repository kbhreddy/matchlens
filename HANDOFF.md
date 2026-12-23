# MatchLens V2.5 development handoff

## Batch completion workflow

For every approved batch, run tests and request independent code review by
a different model. Resolve material findings, add regression tests and
recheck the fixes before local finalization. Record the result here, then
open the runnable feature or readable report on the development Mac and
verify launch. Follow the local master prompt for privacy and publication.
The [footage-to-video goal](ROADMAP.md#footage-to-tactical-video) is planned
for V3 and V4. V2.5 still uses structured tracking.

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
Batch 4E requires approval. Review the [DFL event investigation](data/TRACKING.md#koln-bayern-event-feed)
before adding timeline markers. The original XML is installed locally alongside
the verified pair. Its kickoff offsets differ by half, and substitution times
differ from observed lineup changes. Preserve those differences. Never reuse
Premier League events for the Bundesliga replay. Use High reasoning effort for
clock alignment and identity checks, then Medium for routine implementation.

Batch 5 profiling and release preparation remain pending. SQL with SQLite,
FastAPI, Docker and PostgreSQL follow as separate engineering milestones.
