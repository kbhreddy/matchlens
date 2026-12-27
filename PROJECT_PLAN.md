# MatchLens V2 engineering plan

## Permanent competition scope

Across all versions, MatchLens covers real league matches from the Premier League
(England), La Liga (Spain), Bundesliga (Germany), Serie A (Italy) and Ligue 1
(France). This applies to real-match analysis, tracking, footage, demonstrations,
screenshots and published examples.

Verify the competition and season from provider metadata before selecting a
fixture. Club membership alone cannot establish eligibility. Exclude cups,
continental competitions, lower divisions and unidentified competitions.
Check usage rights separately. Keep fictional demos visibly labeled synthetic.

Metrica's anonymous sample is reserved for technical tests only. Prioritize
[verified Bundesliga tracking fixtures](data/TRACKING.md#bundesliga-demo-priority)
for real-match demos. The V2 CLI remains a general local file reader. Its ability
to parse a custom file does not establish that the match qualifies.

## Product goal · match footage to tactical video

The [video milestones](ROADMAP.md#footage-to-tactical-video) target an
original MatchLens broadcast overlay and overhead minimap. A Copa del Rey
reference informs visual design only. Cup footage is excluded. Start with
one locally processed, permitted 60-second wide broadcast shot. Verify
competition, season and rights before import. Analysis must work without
provider tracking, event feeds or reference annotations at inference.

- **Time and geometry.** Retain source timestamps, detected image positions
  and confidence. Map player ground contact points to pitch metres using
  visible landmarks and known field dimensions. Recheck calibration as the
  camera moves. Reset it on cuts. Hide unsupported projections, including
  ground positions for an airborne ball when its location is ambiguous.
- **Identity.** Track visible players and ball separately. Keep track IDs
  distinct from player identities. Offer team and shirt-number OCR evidence
  for human confirmation. Keep ambiguous associations anonymous and record
  corrections with their time ranges.
- **Passes.** Infer candidate transfers from visible ball motion and changes
  of control. Preserve timestamps, endpoint tracks and uncertainty. Count
  each accepted completion once on a directed sender-to-receiver edge.
  Keep unresolved transfers separate and trace every edge to its clips.
- **Movement.** Compute distance and speed only over contiguous visible
  intervals with reliable metric calibration, identity continuity and valid
  time deltas. Show observed duration and gaps. Never extrapolate to a full
  match or bridge occlusions, camera cuts or replays.
- **Review.** Synchronize source, overlay and minimap on one timeline.
  Distinguish detections, estimates and human confirmations during review
  and export. Leave unseen players absent and show unavailable intervals.

## Current scope

Batch 5B adds the local Next.js match browser and a first-half preview.
The eventual Studio should keep the match visible as the main view, with
a camera footprint on a synchronized pitch map, a selectable player panel
and a timestamped action strip. A pass should link the sender and receiver
to the underlying evidence. A recovery should replace the pass display.
On small screens stack the details below the video and let people hide
labels. Show speed, distance, nearest opponent and possession only where
the underlying observations support them.

Studio (5C) uses structured tracking. Dashboards (5D) use recorded StatsBomb
events. Passing is aggregated on the server through the `passing.py`
reducer. Shot and timeline views reuse the paged event endpoint. Batch 5D.1
adds optional lineup metadata keyed by match, team and player. The browser
filters drawn links independently of the analytics totals.

Batch 6A adds a separate local footage workspace. A fixture comes from
the read-only catalogue or an explicit API-Football lookup. A worker
decodes the selected interval, saves source presentation timestamps and
checks them against a silent browser preview. Temporary files stay separate
from the database. Batch 6B adds optional pixel-based observations from the
silent preview. A separate OpenCV worker keeps expensive inference off the
request thread, checks decoded times against the ledger and leaves the
structured tracking pipeline untouched. Each shot has anonymous tracks,
colour groups and independent calibration checks. Browser-only shirt
corrections stay within continuous visible intervals. The synthetic and
upload detectors need separate evaluations. Batch 6B.1 checks the worker
before transfer, optimizes large recordings and starts analysis on the
server once the preview passes timing checks. The first real clip exposed
missed balls and unsupported partial pitch views. Resolve those limitations
before using the estimates for tactical reconstruction or export.

The standalone Python engine supports local event analysis, comparable match reports, spatial shot and pass maps, cumulative xG and directed player networks. [Release verification](RELEASE.md) describes how to reproduce the checks. The [roadmap](ROADMAP.md) records the individual batches.

## Module boundaries

| Module | Responsibility |
| --- | --- |
| loader.py | Select local metadata and share the original events across optional single-match analyses |
| models.py and analysis.py | Preserve match identity, source shot evidence, team totals and coverage warnings |
| batch.py | Deduplicate fixture keys and aggregate each team within competition and season |
| export.py | Produce and validate versioned match and batch documents |
| shots.py and passing.py | Build shot timelines, passing metrics and directed edges without graphics dependencies |
| football_events.py | Attribute StatsBomb sanctions, defensive actions, restarts, fouls, offsides and substitutions to teams and players with [source evidence](data/EVENTS.md) |
| plots.py and pass_plots.py | Render local static reports using optional plotting packages |
| match_analysis.py | Parse CLI options, print the report and return exit status |
| verify_release.py | Verify pinned local fixtures and compare reports against event records |
| tracking/ and web_replay.py | Validate tracking sources and project them to the web replay contract |
| database/ | Versioned SQLite schema, idempotent imports of analysis results and read queries. Standard library only |
| api/ | Local read-only FastAPI over database/ and the tracking adapters |

## Data layer decisions

- Importers store what the analysis modules decide, including statistic
  credits. SQL only counts them, so football rules live in one place.
- Provider IDs are unique per source, so identity is (source, source_ref).
- Tracking frames stay in their source files. The database holds relative
  locations and digests, and the API reads bounded windows.
- Coverage is stored per match. Counts are null, not zero, when unknown.
- SQL stays close to the PostgreSQL subset. Porting needs identity columns,
  a PostgreSQL driver and ILIKE for case-insensitive search.

## Boundaries for future development

Keep the Python engine usable without a website. The product is moving web-first (see the [roadmap](ROADMAP.md)), with the API local by default. Tracking and video require separate evidence, evaluation and approval. No public deployment or external inference is included.
