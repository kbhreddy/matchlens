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

## V2.5 status and proposed next steps

Batch 4D added [football events](data/EVENTS.md) and a GitHub Actions workflow. Batches 1–4C cover
tracking validation, pitch rendering, playback, player interaction, the
desktop redesign and verified Köln–Bayern clips. V2.5 remains in development.

### Match events and engineering skills

Each stage has its own verification step. Batch 5 is next, pending approval.
Keep the existing V2 CLI and versioned JSON contracts stable. Apply the
[Big Five requirement](PROJECT_PLAN.md#permanent-competition-scope) throughout.
Use synthetic examples publicly and reserve Metrica for tests.

| Proposed order | Work | Acceptance check |
| --- | --- | --- |
| 4D · Complete locally | StatsBomb event report, synthetic fixture and GitHub Actions workflow. | Reconciled all five pinned fixtures. Tested partial coverage, duplicates and disciplinary edge cases. Hosted CI awaits an approved push. |
| 4E · Complete locally | [J03WMX clip events](data/TRACKING.md#koln-bayern-event-feed), a paged list and seekable markers. | Checked both halves and all ten lineup changes. The early first kickoff has no seek target. |
| 4F · Complete locally | Ball status, height and restart markers. | Keep held positions distinct from live samples. |
| 4G · Local web preparation | Shared agent workflow and offline synthetic browser replay. | Compare the browser payload to the validated Python clip and check seeking at desktop and phone widths. |
| 5 · V2.5 readiness | Profile clip loading and playback, check controls and layouts, prepare demo and release documentation. | Recheck synthetic and local replay, V2 compatibility and data exclusions. Public release requires separate approval. |
| Engineering · SQL | Use Python sqlite3 for fixtures, teams, players, shots, passes and additional events. Include repeatable imports and SQL queries for match summaries and player rankings. | Import twice without duplicates. Verify joins, grouped counts and known xG against the Python results. |
| Engineering · FastAPI | Add an optional read-only API for fixtures, match stats and filtered events over the query layer. | Test response schemas, invalid filters, missing fixtures and unknown values. Keep Studio independent of the server. |
| Engineering · Docker | Package the CLI and API with a Dockerfile, a synthetic example and explicit local data mounts. | Build and smoke-test the image. Exclude raw data, databases, credentials and reports from the build context. |
| Engineering · PostgreSQL | Exercise the same MatchLens queries on PostgreSQL as an optional backend after SQLite. Account and saved-match features belong to Barça Intelligence. | Test migrations and compare query results on the same synthetic fixture across both databases. |

The [4D workflow](.github/workflows/tests.yml) targets every push and pull
request using synthetic data, including headless Studio checks. Add API,
database and container checks as those components land. Keep private fixture
checks local. Automated deployment is a separate future decision.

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
