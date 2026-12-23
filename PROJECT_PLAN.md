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

A user should be able to choose a permitted match video, see which sections
can be analyzed, review a synchronized overhead tactical replay and export a
video. Keep processing local by default. The permanent competition scope
applies to footage as well as tracking. A file chooser or upload alone
does not verify the competition, season or permission to use a recording.

Start with a continuous wide shot. A broadcast may contain cuts, close-ups,
replays and players outside the frame. Show unavailable intervals and partial
lineups. Keep estimated positions and uncertain identities visibly distinct
from observations. Never fill unseen players from event data. The
[video milestones](ROADMAP.md#footage-to-tactical-video) describe future work.

## Current scope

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
