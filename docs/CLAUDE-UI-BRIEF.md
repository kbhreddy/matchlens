# MatchLens Tactical Studio · Liquid Glass UI brief

Work as the desktop UI designer and Pygame engineer for MatchLens V2.5.
Implement a clean, restrained interface inspired by iOS Liquid Glass.
Make it easy to follow a player's movement, pause on a moment, and inspect
the evidence without losing sight of the ball.

## Start from the current local checkout

Check `git status -sb` and read [HANDOFF.md](../HANDOFF.md), the
[Playback Controls](../README.md#playback-controls) and the Studio source.
Inspect these actual synthetic screenshots before editing.

- [Selected player and trail at 1200 × 860](../examples/tracking/studio.png)
- [Compact window at 540 × 400](../examples/tracking/studio-compact.png)
- [Complete keyboard and mouse guide](../examples/tracking/playback-controls.png)

Batches 1–3 delivered validated tracking data, a native pitch and timed
replay. Batch 4 interaction is implemented. Your task is the visual pass.
Use the existing Python 3.13 and pygame-ce 2.5.8 environment. Work in
`studio/` and related UI tests. Leave tracking, clock, analytics, exports,
dependencies and source data unchanged. Preserve unrelated local edits.
Use only the fictional demo. Skip private instructions, raw files, credentials,
archives and unrelated reports. Do not upload project files, install plugins,
commit, push, or start release work.

## Design and implement

1. Keep the pitch dominant. Retain navy, teal and burnt orange for recognition.
   Use a clear type scale, tabular-looking time labels, generous spacing and
   a quiet background. Explore a dark surround with a light pitch.
2. Give the transport bar, selected-player details and guide a consistent
   material. Use tinted translucent surfaces, fine highlights, restrained
   shadows and soft corners. Reserve blur for cached surfaces where it helps.
   Keep numbers and icons legible in motion. Avoid full-window blur each frame.
3. Group play, pause, replay, restart, stepping, time, frame, speed and
   seeking into one obvious transport area. Keep the timeline easy to grab.
   Provide clear hover and pressed states. Keep the Playback Controls button
   discoverable, including in compact view. Preserve every shortcut and the
   guide's pause, input isolation and resume behavior.
4. Show track, team, supplied identity when available, coordinates in metres,
   missing status and trail toggle without covering players or the ball.
   Keep the synthetic label visible. Never infer player names, roles or
   possession. Keep hit testing and drawing on the same pitch projection.
5. Keep layout responsive down to 480 × 350. Use pygame-ce surfaces and
   system fonts. Avoid web frameworks, new services and proprietary assets.

## Verify before handing back

Run `.venv/bin/python -m studio --frame 180`. Select N05, toggle the trail,
drag backward and resume. Select H07 before frame 200 and check that missing
positions never leave an old marker. Check frame 304 for the missing ball.
Test the controls guide while playing and paused. Verify keyboard and mouse
operation, repeated resizing, clutter near the ball and the smallest layout.
Run `.venv/bin/python -m unittest discover -s tests`. Add focused tests for
changed behavior. Save synthetic before/after screenshots in ignored
`reports/ui-review/`. Inspect the output at desktop and compact sizes.
Report changed files, visual decisions, test results and remaining issues.
Leave the changes available locally for review.
