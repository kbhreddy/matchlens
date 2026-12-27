# MatchLens shared workflow

Codex reads this file. Claude Code imports it from CLAUDE.md. Use the same
checkout and branch for a handoff. Follow the user's current scope and local
V2.5-MASTER-PROMPT.md when available. For a new batch read that brief first,
then HANDOFF.md, ROADMAP.md, PROJECT_PLAN.md and README.md. On resumption
check the saved commit against git status, git log and the actual diff.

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
commit. Open and verify the result on the development Mac. No public push,
deployment, external review uploads or release without explicit approval.

At each completed milestone and end-of-day stop, update HANDOFF.md with
verified progress, open issues and the next approved scope. Commit reviewed
changes locally, refresh Handshake with the final commit and report any
GitHub sync pending. Before an approved push, check the remote and review
the entire outgoing range for private data, secrets and author identities.

For each web milestone, capture representative desktop and phone screenshots
in ignored reports/, inspect them and include them in the completion reply.
Open the finished preview on the Mac and verify the URL. Keep the interview
guide current with engineering decisions, limitations and evidence. At
project completion reserve a guided walkthrough and mock interview with
the owner, including questions about their own contributions and AI use.
