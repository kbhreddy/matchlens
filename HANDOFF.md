# MatchLens V2.5 development handoff

## Batch 2 complete — static pitch renderer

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

## Next session — Batch 3 playback and controls

Start with a Pygame-independent playback clock and tests, then connect
play/pause, restart, frame stepping, timeline seeking and speed controls.
Keep the timestamp and frame ID visible. Replace
the static event wait with a timed loop while playing. Test pause, resume,
speed changes, deterministic seeking and stepping, period boundaries, gaps
and end-of-sequence behavior independently of Pygame. Retain the synthetic
demo until the approved Bundesliga source can be validated and loaded.
Keep event locations separate from tracks. Defer computer vision to V3.

## UI direction and Claude Code collaboration

The Batch 2 layout is a working prototype. Use Apple's iOS Liquid Glass
as inspiration for a simple, easy-to-navigate Studio. Keep the pitch,
players and ball in focus. Explore a compact floating playback bar,
rounded translucent panels, clear typography and subtle highlights.
Keep controls legible over both teams and pitch markings. Try a dark
theme and gentle transitions during design exploration.

Prioritize contrast and smooth playback over blur. If real-time blur
slows Pygame or obscures the action, use a more opaque tinted surface.
Check compact and full-size windows with the synthetic demo in motion.

- **After Batch 3**, Codex should prepare a UI brief for Claude Code
  with synthetic screenshots, working controls and layout constraints.
- **Batch 4** will pair Claude Code's design exploration with player
  selection, information panels and trails. Review and integrate the
  designs together in `studio/`. Codex retains responsibility for tracking
  integrity, coordinate accuracy and deterministic playback.
- **Batch 5** will refine spacing, typography and interaction details.
  Codex will verify usability, rendering performance and regressions
  before release.
