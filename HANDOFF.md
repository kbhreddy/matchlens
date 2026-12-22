# MatchLens V2.5 development handoff

## Batch 4 interaction complete · UI design pass next

Start with the [Claude Code design brief](docs/CLAUDE-UI-BRIEF.md).
The current local feature branch includes playback and player interaction.
The Liquid Glass design pass and subsequent review are pending.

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
match before rendering. The IDSSE adapter is still pending.

## Next milestone

Review the visual changes against the [design brief](docs/CLAUDE-UI-BRIEF.md)
and verify keyboard and mouse interaction at full and compact sizes.
Batch 5 covers final profiling, regression checks, demo preparation and
release readiness. Real Bundesliga playback still requires a validated adapter.
