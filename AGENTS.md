# MatchLens shared workflow

Codex reads this file. Claude Code imports it from CLAUDE.md. Use the same
checkout and branch for a handoff. Follow the user's current scope and local
V2.5-MASTER-PROMPT.md when available. For a new batch read that brief first,
then HANDOFF.md, ROADMAP.md, PROJECT_PLAN.md and README.md. On resumption
check the saved commit against git status, git log and the actual diff.

## Permanent visual benchmark

Before building, modifying **or testing** any UI or overlay feature, every
lead and UI specialist must inspect the actual private recording at
`data/local/reference/matchlens-ux.mov`. On the development Mac, run
`.venv/bin/python data/local/reference/check.py` to verify the saved copy and
extract fresh samples. View those frames and inspect motion directly in the
recording at the relevant timestamps. Static notes alone cannot verify motion.
If missing on a new checkout, obtain the owner’s private copy. Continue
independent work and flag unverified comparisons. This cup recording is a
design reference only. Never use it as match input, training data or proof
for publication. Do not upload it to a tool or check it into Git.

Follow [the review procedure](docs/VISUAL-STANDARD.md) throughout a batch.
Use independent clips, inspect the complete rendered timeline and the first-run
flow, note problem timestamps and change the approach after a failed fix.
Report limitations even when automated checks pass.

## Automated UI Verification (Playwright First)
Whenever any UI, overlay, or upload-flow change is made—or before calling a batch done—you MUST verify it yourself using Playwright instead of asking me to test manually:
1. Start the local MatchLens web server (or reuse the running one) and open it in Playwright.
2. Walk through the actual user flow: upload/select a clip -> trigger analysis -> verify playback, smooth overlay rendering, and Tactical Studio controls.
3. Fail the check immediately if there are any console errors, uncaught page errors, failed network requests, or broken UI states. The only expected request failures are Chrome's own media cancellations that `web/tests/media-policy.js` recognizes: the jump to a local file's index, and the drop of a paused preview download. Each needs matching evidence, loaded metadata, no media error and, for the player, working playback and seeking. Report raw and unexpected counts. Never ignore `ERR_ABORTED` generally, and change the rule only with a reproduction, a failing test and the owner's approval. Run it with `cd web && node tests/strict.js`.
4. Capture and save both a **desktop** (`1440x900`) and **phone** (`390x844`) screenshot under `reports/<batch>/` and inspect them visually for overlapping labels, clipped controls, or stray boxes.
5. Report only what Playwright actually ran, what passed/failed, and the saved screenshot paths.

## One lead at a time

- The active assistant owns integration, checkpoint writes and commits.
  Stop or collect workers before switching leads. Never run two editors
  on the same file. Keep credentials, transcripts and raw data private.
- For independent tasks use Superpowers dispatching-parallel-agents with up
  to two specialists by default. Give each a small brief, exclusive files,
  expected interface and focused test command. Use isolated Git worktrees
  for overlapping changes. Workers return changed paths, test evidence and
  blockers. They do not publish, install packages or update shared state.
- For dependent changes agree on the data contract first. Use synthetic
  fixtures for portable tests. Keep V2 stable, Liquid Glass accessible and
  measured positions, sample times, gaps and unknowns intact. European top
  five leagues only for production. Metrica is for testing only.

## Save progress

The lead refreshes a compact Handshake after planning, after integration,
after review and final verification, and before a switch or usage limit.
Use $handshake close in Codex or /handshake close in Claude Code. Record
branch, HEAD, dirty files, active owners, decisions, tests, blockers and
next action. Keep the rolling note outside Git. Do not copy chat history.
If the skill is unavailable, report that and leave a concise local handoff
in ignored reports/. Never assume an automatic save at a usage limit.

Resume via $handshake or /handshake. A different checkout or branch can
have a different snapshot. Reconcile newer edits before working. If the
previous lead stopped unexpectedly, check for active writers and inspect
uncommitted changes before trusting the note. Approval does not expand
on handoff.

## Finish

Run focused tests then the full suite once integrated. Use Superpowers
requesting-code-review with a different model, the base commit and scoped
diff. Fix material findings, retest and record remaining limitations in
HANDOFF.md. Inspect staged paths, privacy and Git identity before local
commit. Open and verify the result on the development Mac. The owner requests a
reviewed GitHub update on the current development branch after each completed
batch. Use a clean commit and versioned notes with safe synthetic media.
No merge, deployment, external review uploads or release without separate approval.

At each completed milestone and end-of-day stop, update HANDOFF.md with
verified progress, open issues and the next approved scope. Commit reviewed
changes locally, refresh Handshake with the final commit and report any
GitHub sync pending. Before every push, check the remote and review
the entire outgoing range for private data, secrets and author identities.

For each web milestone, capture representative desktop and phone screenshots
in ignored reports/, inspect them and include them in the completion reply.
Open the finished preview on the Mac and verify the URL. At
project completion reserve a guided walkthrough and mock interview with
the owner, including questions about their own contributions and AI use.
