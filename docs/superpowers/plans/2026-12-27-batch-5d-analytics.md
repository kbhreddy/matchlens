# Batch 5D: Analytics dashboards and passing networks

**Goal:** Match analytics (overview, team and player statistics, passing network,
shot map) inside the existing Match Centre, from recorded StatsBomb events.

**Architecture:** One new aggregate endpoint for passing, which feeds database
rows through `passing.py`'s own team reducer. Shots and the timeline reuse
`GET /matches/{id}/events`; team and player figures reuse `/stats`. No schema
change, no new dependency.

## Global constraints

- Null means unknown, never zero. Coverage rules in `database/queries.py` apply.
- Accuracy = completed / attempts with a known outcome; empty is null.
- Stable database ids, never names. Never merge matches or providers.
- StatsBomb coordinates: 120 x 80, each team attacking left to right.
- Pass share is not possession. No estimated possession.
- Tactical Studio behaviour is unchanged. No new packages. Loopback only.
- Shootout (period 5) is excluded from all analytics.

## Contract: `GET /api/v1/matches/{id}/passing`

Query: `period` 1..4, `minute_from` 0..200, `minute_to` 0..200 (inclusive, all
optional). `minute_from > minute_to` is 422 `invalid_request`. Unknown names 422.
404 for an unknown match.

```
{ match_id, source, source_ref, synthetic,            // MatchProvenance
  event_coverage, coordinate_system,
  periods: [int],          // periods with recorded passes, ignoring filters
  max_minute: int|null,    // ignoring filters
  min_located: 3,
  untimed: int,            // passes without a minute, excluded by a minute filter
  teams: [                 // home then away; [] when coverage is not bounded/partial
    { team_id, name, side,
      attempts, completed, incomplete, unknown: int|null, accuracy: float|null,
      network_passes: int|null,   // sum of edge weights
      unlinked: int|null,         // completed - network_passes
      unmapped: int|null,         // start or end location missing
      unattributed: int|null,     // passer unknown
      players: [ { player_id, name: str|null, shirt_number: int|null,
                   position: str|null, starter: bool|null,
                   attempts, completed, incomplete, unknown: int|null,
                   accuracy: float|null, received: int|null,
                   x: float|null, y: float|null,  // mean open-play pass start (no restarts); null if located < min_located
                   located: int } ],
      edges: [ { sender, recipient, weight } ]     // directed, weight desc then ids
    } ] }
```

`received` counts completed passes where both identities are known.
`StatLine` (in `/stats`) gains `shot_assists: int|null` from `passes.shot_assist`.

## Task 1: backend (specialist A)

Files: `database/queries.py`, `api/models.py`, `api/app.py`,
`tests/test_passing_api.py`, `tests/test_reconciliation.py`,
`tests/test_api.py` only if the new field breaks it.

Tests to write first: directed edges A→B and B→A stay separate; missing sender,
missing recipient, self pass and unknown outcome never form edges; `completed ==
network_passes + unlinked`; period and minute filters; substitute keeps own node;
fewer than 3 located passes gives null x/y; partial coverage reports unobserved
counts as null; `not_imported` returns `teams: []`; bad filters 422. Local-data
reconciliation (skipped when `data/raw` is absent): for each imported Premier
League match, endpoint edges and totals equal `passing.analyze_passes`.

## Task 2: web (specialist B)

Files: everything under `web/` (route allowlist, `app/page.tsx`, new
`app/match/*.tsx`, `app/analytics.ts`, `app/analytics.css`, `tests/`).

Tabs: Overview, Stats, Players, Passing, Shots, Squads, Tactical view (when
tracking exists). Keep the labels and texts `tests/browser.js` already asserts.

- Overview: coverage, key comparisons, goal/card/substitution timeline,
  cumulative known xG.
- Stats: grouped Attacking, Passing, Defending, Discipline and restarts.
- Players: sortable table per team.
- Passing: team switch, period and minute filters, minimum-connection slider,
  SVG network with offset two-way arrows, hover/tap/keyboard selection, player
  panel, strongest pairs, unplaced players, coverage and methodology, reset.
- Shots: shot map, team filter, goals highlighted, size = xG, unknown xG drawn
  distinctly, inspection panel, unlocated shots listed.

## Review focus

1. A filter combination with no passes shows an empty state, not zeros or NaN.
2. Shots without xG or location stay visible in lists and are not counted as 0.
3. A failed or slow request after switching match or filter never shows the
   previous match's data.
4. Truncated event pages (`total > items.length`) are flagged, never silent.
5. 320 px width: no horizontal page scroll; the network stays readable.
