# Explaining MatchLens

Use this guide during development. At the end, reserve a dedicated session
to run the demo, trace one request, explain the trade-offs without notes
and practise follow-up questions. Update examples as features ship.

## A short explanation to practise

MatchLens lets someone inspect a football match and connect an event to
where the players were on the pitch. I chose to keep timing and data
quality visible. In the web Studio you can step through a recorded corner,
compare the event timestamp to the restart and inspect a player's motion.
Tactical Studio uses structured data. Footage studio decodes a
local clip and estimates visible player and ball locations from pixels.
I can demonstrate the workflow on a fictional clip. A first private
broadcast trial identified where detection and camera calibration fail.

Describe which choices you made yourself, where coding agents contributed,
what you checked and which reviewer findings changed the implementation.

## Three-minute demo

1. Start FastAPI and Next.js as described in the README. Show a fixture
   with partial coverage. Explain why an unknown value stays distinct from
   a measured zero.
2. With the local Bundesliga fixture, open Studio and jump to 15:00 in H1.
   Select Corner. The event is logged at 15:04.02. The displayed frame is
   15:04.00 and tracking resumes at 15:05.00. The restart button seeks that
   first live sample. Explain why joining the two spots with an animated
   flight would invent movement.
3. Select a player and step a frame. In H2 jump to 35:00, then compare the
   penalty restart and goal. Describe one limitation of the selected player
   chart, including what happens when the window changes.

## From footage to a verified preview

Open Footage studio and run the fictional match. Explain why a successful
decode proves the input pipeline works while player detection still needs
its own evaluation.

1. The browser sends a raw file and a selected fixture key to a local Next.js
   endpoint. FastAPI checks eligibility and the user's confirmation. The
   optional API-Football request uses a fixture ID and server credential.
   Neither the lookup nor the filename proves what the video depicts.
2. A subprocess isolates decoding from interactive requests. It has a time
   limit, uses a private working directory and can be stopped independently.
   This is single-user processing. Multiple servers would need coordinated
   job ownership, access control and storage lifetimes.
3. Variable-rate video makes frame index divided by average frame rate
   unreliable. Compute elapsed seconds as the difference between two
   presentation timestamps multiplied by their time base. MatchLens verifies
   each preview sample against this timeline and flags unusual gaps.
4. Explain a review finding. An anamorphic 1440 × 1080 image with 4:3 pixels
   should display at 16:9. A regression test checks a 1280 × 720 square-pixel
   preview, including the rotated case. Another case covers leading samples
   hidden by a QuickTime edit list. Both matter for future pitch calibration.

Practise tracing `web/app/footage/page.tsx` through the local proxy to
`api/footage.py`, `api/fixtures.py` and `api/video_worker.py`. Distinguish
your product decisions, the agents' implementation and Claude's review.

## From an image to a point on the pitch

Choose **Analyze footage**, seek to five seconds and select a player.

- **Detection and tracking.** The upload model finds people and possible
  sports balls. A short motion history helps link consecutive detections.
  The viewer emits only observations. A missing ball stays unknown.
  A track ID does not establish a player's name. The reviewer can confirm
  a shirt number for one visible interval.
- **How did you test the colours?** Estimate the grass hue per frame
  and learn two supported shirt colours for the clip. Keep those colours
  across cuts while clearing evidence about individual tracks. A small
  patch needs two recent agreeing readings and current matching evidence.
  Count changes between a colour and unknown on consecutive observations.
  A consistent mistake can score well, so assess team accuracy separately
  with manually labelled kits. A reviewer found that a fixed grass filter
  erased emerald shirts on an olive pitch. Explain the regression test.
- **Why did the overlay disappear?** The old fullscreen button expanded
  only the video element. The new button expands the wrapper containing
  the video, SVG and playback controls. Check the SVG transformation
  against the displayed picture after letterboxing. An aligned overlay
  still needs accurate detections.
- **Geometry.** A homography maps points on one plane to another. Pitch
  markings constrain the camera transform. Approximate the player's ground
  contact at the bottom centre of the box. A ball in flight violates the
  ground-plane assumption, so projecting it could produce a false position.
- **Timing.** The preview starts at zero. A frame's original timestamp and
  time base link it back to the source. Claude identified a rounding mismatch
  at 500.5 ms and a risk of carrying identities across similar-looking cuts.
  Explain how tests now cover both.
- **Evidence.** The demo's detector knows what the artificial sprites look
  like. The general upload detector missed every ball on that same animation.
  Neither result predicts real-match performance. Explain how to annotate a
  separate permitted shot, count false positives, misses and ID switches,
  and measure projection error on points excluded from the camera fit.

## What did the first broadcast trial prove?

- **Walk through one upload.** The browser displays a local object URL.
  A small request checks the fixture, confirmation and worker availability.
  FastAPI repeats those checks because the worker might become busy in
  between. It streams the file to private temporary storage. The decoder
  trims stable borders and scales the picture before analysis begins.
- **Explain the metric.** A frame with one detected official and ten missed
  players still counts toward person coverage. On four manually labelled
  samples, 50 of 57 predictions matched a player, and 50 of 63 labelled
  players were found. The same numerator answers two different questions.
  This small sample cannot establish accuracy on other matches.
- **Explain the blank map.** A broadcast often shows only part of the pitch.
  The current method requires both penalty areas. Without that evidence
  the system can show image coordinates while withholding pitch coordinates.
  The ball was visible on all four samples and missed on every one.
- **Discuss one review change.** Describe how a late border change could
  force a second decode. Explain why progress should never rewind and why
  the two passes need a bounded budget. Identify the contributions of the
  project owner, both specialists, the integrator and the Claude reviewer.

## Match analytics and passing networks

**The graph.** A passing network is a directed, weighted graph. Each node is
a player; an edge A→B weighs the completed passes A played to B. A→B and
B→A are different edges. An edge needs a completed pass with two known,
different players. The weights therefore sum to completed passes minus the
"unlinked" ones, and the page shows both so the sum can be checked.

**Accuracy.** Completed divided by attempts with a known outcome. StatsBomb
marks a completed pass by leaving the outcome out; "Unknown" stays unknown
and leaves the denominator. No attempts gives no percentage, not 0%.

**Where aggregation happens.** SQL selects one match's passes joined to
names. Python filters by period and minute and calls the same reducer as the
command-line analysis. I could have written `GROUP BY` queries, but then two
definitions could drift. About a thousand rows per match makes this cheap
(about 5 ms locally). The browser gets roughly 3 KB compressed instead of
every pass. Shots number a few dozen, so the browser reads them from the
event endpoint and sums xG itself; it warns if a page was truncated.

**Coordinates.** StatsBomb uses a 120 × 80 pitch with each team attacking
left to right, so one team can be drawn at a time without flipping. DFL
tracking uses metres. They come from different matches and are never mixed.
A node is the mean start of open-play passes. It shows where someone played
passes from, not where they stood.

**Trace a request.** web/app/match/Passing.tsx → web/app/data.ts →
web/app/api/v1/[...parts]/route.ts → api/app.py → database/queries.py
`passing` → passing.py `_team_report` → back to the SVG. Arrow offsets and
node nudging in web/app/analytics.ts change the picture, never the numbers.

**Why store a nickname on the lineup?** A display name or shirt number can
vary by match. I join on match, team and player IDs. An unused bench entry
cannot create an appearance. When two sources disagree or teammates share
a number, the UI can show initials while keeping the original identity.

**Why do the numbers on the pitch differ from the player panel?** The
slider hides weaker arrows and some players lack enough observed pass
starts to place them. The pitch counts only drawn passes. The player panel
still includes every connection in the selected period. I verified this
by comparing the weighted edges before and after the display changes.

**Coverage.** "Bounded" means the event file has both halves from start to
end, so an absent count is zero. "Partial" shows only what was observed.
This is why a dash and a 0 differ.

**Testing.** Synthetic rows cover direction, missing players, self passes,
filters, restarts and coverage. A reconciliation test compares the endpoint
with the Python report on real local files; it skips in CI, where private
data is absent. Browser tests mock the states synthetic data cannot produce.

**Real defects from review.** Node labels took the last word of a legal
name, so Sergio Agüero appeared as "Castillo". The fix shows shirt numbers
and full names, because guessing a surname rule is unreliable. Throw-ins
and corners had pulled full-backs to the touchline; positions now use open
play. Ask yourself why all reconciliation tests passed with both defects.

**Limits.** Event data has no off-ball movement, pressure on the receiver or
intended target of a failed pass. Volume is not quality: defenders
exchanging passes make heavy edges. Pass share is not possession. xG is the
provider's model; MatchLens does not train one.

**Model questions.**

- *Why is `network_passes` separate from `completed`?* A completed pass with
  an unknown recipient counts as completed but cannot form an edge.
- *Why ids and not names?* Names repeat and change; a substitute is a
  different node from the player replaced.
- *What would you change at season scale?* Aggregate in SQL or precompute
  per match, keeping this reducer as the reference test.

**Practise.** Explain `_team_report` line by line. Add a "progressive pass"
filter on paper: what definition, which fields, which tests?

## Trace one request on a whiteboard

- SQLite stores identity, fixture summaries and tracking references. Why
  keep individual tracking frames in their original files? Avoid a duplicate
  import, at the cost of needing the verified files for playback.
- Next.js restricts local requests to a small read-only API. FastAPI
  validates parameters and selects one period and a bounded window.
  Trace web/app/clock.ts → web/app/api/v1/[...parts]/route.ts →
  api/tracking.py → tracking/idsse.py → web_replay.py → web/app/Pitch.tsx.
- React reads a playback clock. At 25 Hz a sample lasts 40 ms. The browser
  refresh rate is independent. A delayed display tick can skip rendering a
  sample, but stepping still visits it. A prefetched window keeps elapsed
  time across a boundary. A gap pauses on the first available sample after it.
- A 30-second window has up to 750 frames at 25 Hz. The clock can prefetch
  one more. Compare memory and seek latency with downloading a whole half.
  Explain why the pinned digest cache assumes stable local file metadata.

## Questions to answer without notes

- How do you know the web view agrees with the source? Demonstrate a real
  timestamp comparison and a synthetic gap test. Explain the difference
  between matching a provider and proving physical accuracy.
- Why did the reviewer test 29.96 seconds? Reproduce the consequence of
  restarting the clock at 30.00 after an 80 ms tick.
- A player moves 3 m in a straight line in 0.5 s. Explain 21.6 km/h,
  displacement versus path length, and how position noise affects each.
  Why are these window estimates unsuitable as full-match totals?
- What does a ball near a player prove? Proximity alone cannot establish a
  pass, identity or possession. Explain how off-screen players and camera
  changes complicate a future broadcast-only version.
- Which part would you redesign for public deployment? Discuss data rights,
  authentication, service isolation and monitoring before scaling.

## Final learning session

Practise a 60-second pitch, a five-minute architecture walkthrough and a
15-minute mock technical interview. Have the interviewer vary the examples.
For every uncertain answer, find the relevant code or test and retry in
your own words. Finish by changing a small requirement and writing a
regression test yourself.

## Debugging example · disappearing numbers

The first renderer hid both numbers below a 3.2 m separation. A pair moving
back and forth across that threshold caused repeated toggles. Explain why
the presentation layer now separates badges while preserving each point.
Contrast blending the display between adjacent measured positions with
inventing a ball trajectory during a stoppage. At 25 Hz the samples are
40 ms apart. A screen can show several intermediate positions, but these
are not additional measurements. Demonstrate the difference by pausing,
stepping and toggling Numbers.
