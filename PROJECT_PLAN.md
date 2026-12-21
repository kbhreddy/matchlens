# MatchLens V2 engineering plan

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
| plots.py and pass_plots.py | Render local static reports using optional plotting packages |
| match_analysis.py | Parse CLI options, print the report and return exit status |
| verify_release.py | Verify pinned local fixtures and compare reports against event records |

## Boundaries for future development

Keep the Python engine usable without a website. Tracking and video require separate evidence, evaluation and approval. No web integration or external inference is included.
