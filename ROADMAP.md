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

Through 6B.2, upload and analysis work locally. One permitted highlights
recording exercised the complete upload flow. The detector missed the ball
and the mapper never calibrated. Each new batch needs approval.

| Order | Work | Acceptance check |
| --- | --- | --- |
| 5A · Complete locally | SQLite schema, idempotent imports and read-only FastAPI. | API statistics equal the Python analysis on the demos and five fixtures. |
| 5B · Complete locally | Next.js Liquid Glass match browser over the local API. | Browse the catalogue by keyboard and touch at desktop and phone widths. Check loading, empty and error states. |
| 5C · Complete locally | Web Tactical Studio with synchronized playback and seeking. | Compare positions, sample times, gaps, ball state, restarts and events with the desktop reference after seeks and frame steps. |
| 5D · Complete locally | Match dashboards and directed passing networks. | Reconcile counts and edges with API evidence. Distinguish missing coverage from zero. |
| 5D.1 · Complete locally | Match-specific labels, clearer passing networks and mobile controls. | Preserve graph weights and analytics, handle disputed shirts and check Chrome and WebKit. |
| 6A · Built locally | Local broadcast import, background processing and optional API-Football fixture lookup. | Synthetic preview and timestamps verified. Repeat with one permitted real clip and check live provider access. |
| 6B · Prototype built locally | Detect and track players and ball, calibrate the camera and review shirt numbers. | Measure detection errors, track switches, pitch error and identity coverage against manual labels. |
| 6B.1 · Built locally | Upload and optimize a recording, then analyze automatically. | Original large MOV tested. Four hand-labelled samples and detection limitations recorded in HANDOFF.md. |
| 6B.2 · Player tracking checkpoint | Camera motion compensation, stable outlines, bounded gap estimates and raw inspection. | Short display gaps fell 83% on one recording. The 95% target and five independent broadcasts remain open. |
| 6B.3 · Proposed | Improve small-ball detection and partial-view calibration. | Test occlusion, pitch landmarks, restarts and cuts on independent footage. |
| 6B.4 · Proposed | Verify player identities and kit recognition. | Validate numbers and teams against manual labels. Keep ambiguous identities unknown. |
| 6C | Connect footage to synchronized broadcast, tactical and split views. Plan export separately. | Check pass pairs, movement estimates, coverage and overlay timing against the source and independent annotations. |
| 7 | PostgreSQL, Docker and private beta preparation. | Same query results on both databases. Images exclude private data. |

### V2.5 readiness checks still open

Remaining checks before release should profile desktop clip
loading and playback (including the event panel and dense timelines), check
controls and layouts, verify Safari, prepare the demo and release
documentation, and recheck V2 compatibility and data exclusions. Windows and
Linux Studio remain unverified. Check hosted CI on the development branch. Public
release needs separate approval.

The [CI workflow](.github/workflows/tests.yml) runs standard-library, graphics, web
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

Use the [persistent visual benchmark](docs/VISUAL-STANDARD.md) before UI
work and verification. The 6B.1 refinement separates stabilized display
boxes from raw samples. Test across independently permitted broadcasts
with different kit combinations, score graphics, occlusions, camera angles,
lighting and lengths. Record errors by timestamp through the whole clip.
Do not infer production readiness from one recording or the fictional demo.

The next benchmark needs **one permitted continuous 60-second broadcast clip** from a
verified [eligible league](PROJECT_PLAN.md#permanent-competition-scope).
Choose a clean, continuous wide shot of live play. At inference the only
play data comes from the video. Keep annotations and any reference tracks
for evaluation. V2.5 continues to use structured tracking.

1. **6A · V3 input.** Check competition, season and usage rights locally.
   Preserve rotation and presentation timestamps. Verify preview boundaries
   and log decode gaps, processing time and peak memory.
2. **6B · V3 observations.** Score player and ball precision and recall
   separately. Count identity switches after occlusions. Check pitch projection
   on held-out landmarks during pans and zooms. Compare shirt-number OCR with
   manual labels and report how often a reviewer can confirm an identity.
   The fictional clip has separate artwork-specific detection. Its results
   cannot establish broadcast performance. Before inferring passes, benchmark
   the upload model on an authorized clip with manually labelled players,
   ball visibility, identities and landmarks. Record failures separately
   for small balls, cuts and partially visible pitch markings.
3. **6C and later · V4 synchronized Studio, analysis and export.** Check inferred pass times, senders and
   receivers against manual labels. Reconcile directed network weights with
   accepted passes. Report visible seconds alongside distance and speed.
   Compare movement estimates with independent metric measurements where
   available and label unvalidated estimates. Check the broadcast overlay
   and minimap at seeks and at the start, middle and end of the exported MP4.
   Report drift in frames.

Before longer recordings, test cuts, replays, close-ups, occlusion and
calibration loss with synthetic cases or separately permitted footage.
Verify that unsupported intervals suppress graphics and accumulation,
then check recovery after reacquiring the pitch and players. Report
untested cases separately from observed results.

The longer-term goal is an authorized local upload or supported link,
including eligible YouTube highlights, through to a synchronized Studio.
For full matches, verify bounded memory, recovery after interruption,
camera cuts and track continuity across overlapping chunks on a single
90-minute clock. The current importer accepts short local footage only.

## Player visualization (decided 31 December 2026, not built)

The owner approved this for the future broadcast presentation phase. The
default player marker will be a thin, perspective-aware team-coloured
elliptical ring anchored beneath each player, following the private broadcast
reference. That phase also adds compact labels with verified names and shirt
numbers, subtle selection highlights and tactical lines and shapes. Bounding
boxes stay in the data for computer vision and remain available in debug mode.
Uncertain or unavailable positions are shown honestly: no ring where there is
no measurement, and no name or number that is not verified. No visual change
was made in 6B.13.

## Future experiments

V5 explainable analysis should link each tactical claim to a timestamp,
event or measured interval. Separate measurements from interpretation
and withhold unsupported claims.

## Final learning and interview milestone

After the product work, reserve a dedicated walkthrough and mock technical
interview. Trace a fixture
from source to screen, reproduce a bug and its test, discuss limitations
and explain the owner's decisions and contributions in their own words.
