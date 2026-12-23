# Football events · report 1.0.0

The event report uses the [StatsBomb Open Data specification](https://github.com/hudl/open-data/blob/master/doc/StatsBomb%20Open%20Data%20Specification%20v1.1.pdf)
and [pinned competition metadata](https://github.com/hudl/open-data/blob/4b73468fc5b0f1950f9f66fada70ad3a4f9327cb/data/competitions.json).
The new analysis checks competition ID and name against the five supported
leagues. The local loader checks the selected competition and season IDs.
The only fictional competition label accepted is `Synthetic demo`.
Keep real inputs and results local under the [source terms](SOURCE.md).

## Reading a report

`events_schema_version` is independent of V2 match, batch, pass and shot formats.
The header identifies provider, synthetic status, competition, season and match.
Use the exact ordered snapshot supplied by `load_match_with_events`. The loader
pairs local files by match ID. The event stream alone cannot prove that pairing.

- `events` contains relevant source records in input order, with IDs, source index,
  period, clock fields, team and actor IDs, subtype, outcome and card where present.
  Clock fields remain in provider units. No position or tracking time is inferred.
- Each key in `credits` names a metric and its value identifies the credited player
  or is null. A single source record can support several different metrics. Never
  sum all metrics to get an action count. Linked duplicates retain their source IDs
  and `duplicate_of` with the overlapping credit removed. Repeated IDs are rejected.
- `teams` is in home and away order. Each entry has `counts`, `players` by team
  and player ID, and sparse `unattributed` and `staff_sanctions` counts. Player
  rows include identified actors, starting lineups and incoming substitutes.
  A name alone never identifies a player. Unattributed credits stay in team
  counts. For each measured metric, sum player credits and unattributed credits
  to reproduce the team count. Staff sanctions are separate.
- Periods 1–4 qualify. Shootouts are excluded. A `bounded` snapshot has consecutive
  indexes starting at one, ordered periods and a start and end marker for each
  team in each expected half. Late video starts, early video ends and suspended
  matches force partial coverage. Excluded shootout rows have no bearing on
  coverage. In a bounded stream, zero means no qualifying record in the file.
  These checks cannot prove all actions were collected or all identities resolved.
  For `partial` snapshots, positive values are observed lower bounds and absent
  counts are null. An empty stream is `unavailable`. The original shot/pass demo
  has partial event coverage. Use the [fictional event fixture](../examples/events-demo)
  to exercise bounded coverage.

## Counting rules

| Metric | Evidence |
| --- | --- |
| Cards and dismissals | Read card names from Foul Committed and Bad Behaviour. Yellow Card, Second Yellow and Red Card have distinct buckets. Each second yellow or straight red contributes one dismissal. Never infer a dismissal from two ordinary yellows. Unrecognized card values enter `unknown_cards`. Identical known cards linked across foul and misconduct records count once for the same identified player or staff member. Conflicting linked second-yellow and straight-red descriptions for one identified recipient raise a data error. Explicit manager or staff data is separate when supplied. Missing player identity alone cannot establish a staff sanction. |
| Tackles | Only Duel of type Tackle qualifies. Won, Success In Play and Success Out are successful. Lost In Play and Lost Out are losses. Missing or unfamiliar outcomes stay unknown. These three counts partition attempts. |
| Other defensive actions | Count standalone Interception events as attempts. Report passes typed Interception separately as `interception_passes`. Count clearances, pressures and blocks without an offensive flag set to true. Count Ball Recovery attempts and their flagged failures separately. No combined defensive score is computed. |
| Set pieces | Count passes typed Corner, Free Kick, Throw-in, Goal Kick or Kick Off, and direct shots typed Corner, Free Kick, Kick Off or Penalty. A later action in the same play pattern adds no restart. `corners_awarded` is always null because this feed does not establish the award count. |
| Fouls | Count Foul Committed and Foul Won separately. Use committed records for infringements. The two perspectives need not have equal coverage. |
| Offsides | Count Offside and Pass Offside. Credit the pass recipient where known. For a linked pair on the same team in the same period prefer the explicit Offside. Retain the passer and original `recipient_id`. Flag conflicting known identities with `recipient_conflict`. If the explicit actor is missing, only a single distinct known recipient across linked passes can receive credit. Reject a pass linked to multiple explicit offsides. |
| Substitutions | One Substitution credits `substitutions` to the player leaving and `substitutes_on` to the replacement. Either ID may be missing. Use the former for the number of changes. |

Run `python verify_release.py` with the five [pinned fixtures](SOURCE.md#optional-five-match-verification)
to check event IDs, per-event credits and player and team counts independently
using numeric source codes. The sample contains ordinary yellows only. Synthetic
tests cover other sanctions. The [DFL investigation](TRACKING.md#koln-bayern-event-feed)
uses a separate source and does not feed this report.
