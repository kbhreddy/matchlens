# MatchLens roadmap

V2.0.0 covers local event analysis, comparisons, exports and static reports. See the [architecture](PROJECT_PLAN.md), [verification procedure](RELEASE.md) and [V2.5 handoff](HANDOFF.md).

## V2 milestones

| Milestone | Delivered |
| --- | --- |
| Single-match analysis | Typed records, stable team IDs and shot-level evidence |
| JSON exports | Versioned match schema, coverage checks and reconciliation |
| Multi-match analysis | Duplicate handling, season filters and partial failure reports |
| Shot analysis | Shot locations, outcomes and cumulative known xG |
| Passing | Player summaries, mapped passes and weighted directed connections |
| Verification | Synthetic tests and offline integration checks on five fixtures |

## V2.5 status and web-first plan

Batches 1–4G cover tracking validation, pitch rendering, playback, player
interaction, the desktop redesign, verified Köln–Bayern clips,
[football events](data/EVENTS.md) and a synthetic browser replay. Batch 5A adds
the [local database and API](README.md#local-database-and-api). V2.5 remains in
development. MatchLens is moving to a web-first application (Next.js, React and
TypeScript over FastAPI). The Python desktop Studio stays the reference for
tactical accuracy. Keep the V2 CLI and JSON contracts stable and apply the
[Big Five requirement](PROJECT_PLAN.md#permanent-competition-scope) throughout.

Only 5A is approved. Every later batch needs its own approval.

| Order | Work | Acceptance check |
| --- | --- | --- |
| 5A · Complete locally | SQLite schema, idempotent imports and read-only FastAPI. | API statistics equal the Python analysis on the demos and five fixtures. |
| 5B | Next.js application with the Liquid Glass design. | Browse matches from the API at desktop and phone widths. |
| 5C | Web Tactical Studio and tracking playback (Canvas or WebGL). | Positions, timing, gaps, ball state, restarts and events match the desktop reference. |
| 5D | Match dashboards and football analytics. | Every figure traces to the API and shows unknowns as unknown. |
| 6A | Video upload and background processing. | Local permitted files only, with provenance and limits recorded. |
| 6B | Computer vision: player and ball detection and tracking. | Measured precision and recall on labelled clips. |
| 6C | Pitch calibration and tactical reconstruction. | Checked landmark error. Unobserved intervals stay marked. |
| 7 | PostgreSQL, Docker and private beta preparation. | Same query results on both databases. Images exclude private data. |

### V2.5 readiness checks still open

Fold these into 5B and 5C or run them as their own batch: profile desktop clip
loading and playback (including the event panel and dense timelines), check
controls and layouts, verify Safari, prepare the demo and release
documentation, and recheck V2 compatibility and data exclusions. Windows and
Linux Studio remain unverified. Hosted CI awaits an approved push. Public
release needs separate approval.

The [CI workflow](.github/workflows/tests.yml) runs standard-library, graphics
and API jobs on synthetic data. Keep private fixture checks local. Automated
deployment is a separate future decision. Account and saved-match features
belong to Barça Intelligence.

### Event counting rules for 4D

- Reuse the event snapshot from `loader.load_match_with_events`. Preserve
  provider, fixture, event ID, period, clock, team, player and outcome when
  available. Represent unavailable coverage separately from a verified zero.
- Check both foul and misconduct records for sanctions. Keep first yellows,
  second yellows and straight reds distinct. Count a second-yellow dismissal
  once in dismissal totals. Separate player and staff sanctions when known.
- Distinguish tackle attempts from recorded outcomes and corners taken from
  corners awarded. Avoid double-counting linked records for the same action.
- Add synthetic tests for straight reds, second yellows, missing identities,
  repeated events and valid zero counts. Compare against all five local V2
  fixtures. Never attach their events to Köln–Bayern or infer cards, tackles
  or set pieces from movement alone.

## Footage to tactical video

The intended user flow is to select a permitted video, process it, review
the tactical replay and save a synchronized video. The current Studio reads
structured tracking data. Video input and export are future features.

1. **V3 · Local import.** Start with a 15–30 second wide-angle clip from a
   verified eligible match. Check the file, permissions, competition and season.
   Preserve presentation timestamps and rotation. Preview the selected interval.
2. **V3 · Tracking and calibration.** Detect players and ball, associate tracks,
   estimate the pitch projection and validate on labeled frames. Record missing
   positions, camera cuts, uncertain team assignment and calibration failures.
   Feed time-stamped observations to the existing tracking interface.
3. **V4 · Review and export.** Show the source and overhead view on one
   timeline. Let the user inspect gaps before exporting an overhead MP4 with
   provenance labels. Check duration, drift, period boundaries and seeks
   against the source. Keep unobservable passages visibly marked.
4. **Longer recordings.** Expand to full matches after testing camera changes,
   replays, occlusions, partial pitch coverage, processing time and memory.
   Report unsupported intervals instead of inventing a complete formation.

## Future experiments

| Stage | First experiment | Evidence needed before expanding |
|---|---|---|
| V3 Detection and tracking | Label a short permitted clip. Evaluate player and ball detection separately, then associate players across frames. | Measure precision and recall separately, ball visibility, ID switches, occlusions and processing time. A small or hidden ball is a major risk. |
| V3 Calibration and movement | Map visible pitch landmarks to field coordinates and recalibrate after camera cuts. Start with occupancy heatmaps. | Check held-out landmark error and time coverage. Estimate speed only from validated metric positions and timestamps. Test smoothing against reference tracks and exclude gaps. |
| V4 Tactical replay | Synchronize video, tracks and event passes. Estimate possession from ball proximity and continuity, allowing unknown intervals. | Compare possession transitions and inferred passer/recipient pairs with manual labels. Show timing drift and uncertainty during replay. |
| V5 Explainable analysis | Link each observation to a timestamp, event or measured interval. | Separate measurements from interpretation and withhold unsupported tactical claims. |
