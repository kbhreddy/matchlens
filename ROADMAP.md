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

## Future experiments

The [Big Five requirement](PROJECT_PLAN.md#permanent-competition-scope) applies
to every milestone. Start with the synthetic replay, then prioritize DFL/IDSSE
Bundesliga tracking for real-match demos. Reserve Metrica for testing only.

| Stage | First experiment | Evidence needed before expanding |
|---|---|---|
| V2.5 Pygame Tactical Studio | Replay synthetic or verified Big Five tracking with a shared clock, play, pause and seek. Keep rendering separate from analysis. | Check frame timestamps, IDs, pitch orientation and missing samples. Event data alone cannot establish continuous movement. |
| V3 Detection and tracking | Label a short permitted clip. Evaluate player and ball detection separately, then associate players across frames. | Measure precision and recall separately, ball visibility, ID switches, occlusions and processing time. A small or hidden ball is a major risk. |
| V3 Calibration and movement | Map visible pitch landmarks to field coordinates and recalibrate after camera cuts. Start with occupancy heatmaps. | Check held-out landmark error and time coverage. Estimate speed only from validated metric positions and timestamps. Test smoothing against reference tracks and exclude gaps. |
| V4 Tactical replay | Synchronize video, tracks and event passes. Estimate possession from ball proximity and continuity, allowing unknown intervals. | Compare possession transitions and inferred passer/recipient pairs with manual labels. Show timing drift and uncertainty during replay. |
| V5 Explainable analysis | Link each observation to a timestamp, event or measured interval. | Separate measurements from interpretation and withhold unsupported tactical claims. |
