# MatchLens V2.5 development handoff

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

## Next session — Batch 4 player interaction

After approval, add selection, identity and position details, and trails.
Use the pitch projection for hit testing. Rebuild trails from sequence time
after a seek. Break trails at period changes, identity changes, gaps and
missing samples. Keep anonymous tracks distinct from verified players.

## Claude Code UI brief for Batch 4

Review the synthetic replay at [1200 × 860](examples/tracking/studio.png)
and [540 × 400](examples/tracking/studio-compact.png). Preserve all
[working controls](README.md#tactical-studio-preview-v25-development).
Keep the timeline easy to drag, marker centres fixed to the projection,
the synthetic badge visible and missing coverage readable. Test frame 0
(ball near a label), 200 (missing player) and 304 (missing ball). Use
the compact layout below 840 px wide or 620 px high. The minimum working
size is 480 × 350. Share layout and hitboxes between drawing and input.

The Batch 2 layout is a working prototype. Use Apple's iOS Liquid Glass
as inspiration for a simple, easy-to-navigate Studio. Keep the pitch,
players and ball in focus. Explore a compact floating playback bar,
rounded translucent panels, clear typography and subtle highlights.
Keep controls legible over both teams and pitch markings. Try a dark
theme and gentle transitions during design exploration.

Prioritize contrast and smooth playback over blur. If real-time blur
slows Pygame or obscures the action, use a more opaque tinted surface.
Check compact and full-size windows with the synthetic demo in motion.

- **Batch 4** will pair Claude Code's design exploration with player
  selection, information panels and trails. Review and integrate the
  designs together in `studio/`. Codex retains responsibility for tracking
  integrity, coordinate accuracy and deterministic playback.
- **Batch 5** will refine spacing, typography and interaction details.
  Codex will verify usability, rendering performance and regressions
  before release.
