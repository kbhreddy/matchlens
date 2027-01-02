# MatchLens V2.5 development handoff

## 6B.18 · Approved development checkpoint (2 January 2027)

Codex independently **approved** 6B.18, 6B.18A and 6B.18B as a development
checkpoint. This supersedes the "uncommitted" and "awaiting Codex review"
statements in the three sections below, which are kept as history.
**Production release is NO-GO.**

- 9,025 measured observations with matching rings.
- All 12 corrected comparison videos independently verified with 0 ms timing
  error.
- Test-1 returned to five unexpected cancellations, matching the inherited
  baseline.
- Strict real-upload failures remain unresolved.
- Liquid Glass main-thread overhead remains documented.
- Direct real-time visual motion review and the tracking gate remain
  outstanding.

Next proposed, not authorised: 6B.19.

## 6B.18B · Timing, upload rerun and profiling (1 January 2027, uncommitted, awaiting Codex review)

No product code or test changed. The comparison exporter now ends each video at
the source's next frame; 12 exports match source timing with 0 ms error
(local `reports/6b18b/`).

Test-1 strict rerun: 7 raw, 2 expected, 5 unexpected, matching 6B.13 and 6B.18.
The sixth abort in 6B.18A did not recur. It was on the local upload preview,
which draws no overlay. The strict run still fails. Test-2 and Test-3 were not
rerun (unchanged code; last results 2 and 4).

Main thread, median of six 8 s runs: boxes 0.798 s, 6B.18 0.942 s, glass 0.978 s.
Removing the ring hit ellipses in a scratch build gave 0.943 s, so they cost
about 35 ms. Not changed: a cheaper hit target needs its own interaction tests.
The rest of the rise over boxes is unexplained.

Fresh: 136 Node, 494 Python, typecheck, build, ruff, pyright, smoke,
`footage.js`, strict demo. Not done: watching playback in motion, tracking gate.

## 6B.18A · Liquid Glass rings and review fixes (1 January 2027, uncommitted, awaiting Codex review)

Supersedes the ring look and letters statement in 6B.18 below. The ring is a
dark seat, a team-tinted rim with a faint fill and a white glint, with no
filters. Ring edges now select a player. An optional **Team letters** checkbox
gives a non-colour team identifier and is off by default.

6B.18 comparison videos had wrong timing. New ones use source timestamps and
decode to the intended duration (1x and 4x slow). The timing self-check is in
the local `reports/6b18a/videos.py`, not in the tracked suite.

Checks: 136 Node, 494 Python, typecheck, build, ruff, pyright, `footage.js`,
strict demo (0 unexpected). `npm run smoke` and the tracking gate not run.
Strict real uploads fail: unexpected media aborts Test-1 6 (baseline 5, extra
one unexplained, not rerun), Test-2 2, Test-3 4.

Playback main-thread time, 8 s passage: boxes 0.731 s, 6B.18 0.933 s, glass
0.981 s; at 4x throttle 1.238, 1.026 and 1.173 s. One run of three repeats
each; median frame interval not recorded. The rise over boxes is unresolved.

Evidence (local only): `reports/6b18a/index.html`.

## 6B.18 · Player foot rings and selection (1 January 2027, uncommitted, awaiting Codex review)

The default view now draws one thin team-coloured ellipse at the foot of each
measured box instead of a rectangle. A selected player gets a full ring and a
white outer ring. Team-code chips are gone from the default view; selected,
shirt, **GK**, **REF** and **?** labels stay. **Show raw detections** keeps the
rectangles and all labels. No Python, tracking, API or data change.

Changed: `web/app/footage/{kits.ts,VisionReview.tsx,page.tsx,footage.css}`,
`web/tests/footage.js`, new `web/tests/rings.mjs`, `README.md`.

Fresh checks: 136 Node tests, typecheck, 494 Python tests, ruff, pyright, smoke,
`footage.js`, strict demo (0 unexpected). Strict real uploads, unexpected media
aborts: Test-1 5, Test-2 2, Test-3 4, the same counts as 6B.13, so the real-clip
strict run still fails. The tracking gate was not rerun.

Six saved-analysis passages, one reserved until the design was frozen: 3,046
measurements gave 3,046 rings, unchanged track IDs and no default-view boxes.
Median playback main-thread time over six runs rose from 0.747 to 0.930 s and
from 0.551 to 0.637 s on two 8 s and 6 s windows; p95 frame interval stayed
16.7 ms. A 4x CPU throttle run did not show the rise.

Limitations:

- A partly hidden player's ring can sit on the player in front.
- A box cut off at the bottom edge shows little or no ring.
- Team is shown on the video by ring colour only; cyan is fainter than pink on
  grass. This is harder for colour-blind viewers.
- Clips with many unsure shirts still carry many **?** chips.
- The private reference uses thin boxes with name chips at the inspected times,
  not rings. Motion was checked from frame strips, not watched in real time.

Evidence (local only): `reports/6b18/index.html`.

## 6B.17 · Approved development checkpoint (1 January 2027)

Codex independently reviewed and **approved** the isolated manual calibration
prototype as a development checkpoint. Both final blockers are resolved. This
supersedes the "awaiting review", "incomplete", Pyright and "nothing committed"
statements in the 6B.17 sections below, which are kept as history. The result is
still partial feasibility (B): experimental, not imported by production and not
ready for production. 6B.13 tracking is unchanged.

Verified: 494 Python tests, 16 focused calibration tests, project pyright, ruff
and diff checks. Frozen, web and strict browser results come from earlier passes.

Remaining limitations:

- Pyright run directly on `tests/test_manual_calibration.py`, outside the project
  config, reports 8 diagnostics.
- `fit` accepts numeric text and booleans as coordinates.
- Independence is judged by name and pixel distance, so invented checks or a fit
  click re-entered 4 px or more away are not detected.
- Static `project_supported` does not require verification, and
  `Propagator.matrix` can hold a rejected chain. Use only what `step` returns.
- The first frame is not checked to be the keyframe or to match its size.
- Coverage, camera motion, unseen footage and human landmark checks are as in the
  result section below. One AI annotator.

Next proposed, not approved: a motion model that covers perspective, or more
keyframes, tested on new passages. 6B.18 has not started.

## 6B.17 · Checkpoint blockers (superseded by the approval above)

Supersedes the open Pyright error below. `_numbers` now checks each item before
conversion, so booleans mixed with numbers are refused (old code accepted such a
camera transform and a trusted `(900, True)` check). Both reproduced first.
Fresh: 16 focused and 494 Python tests, project pyright 0 errors, ruff,
`git diff --check`. Pyright run directly on the test file, outside the project
config, still reports diagnostics (at least 8). Frozen, web and strict browser
results are reused, not re-run. `fit` still accepts numeric text and booleans.
Nothing committed.

## 6B.17 · Final safety pass (superseded: the pyright error below is fixed)

Fixed three defects Codex found, each reproduced first: `step` now returns a
copy (a caller's edit moved a stationary point from 94.00 to 94.25 m); malformed
camera motion ends propagation as `invalid transform`; malformed or missing
held-out evidence raises `Rejected`, and scoring uses the validated pixels.

Passed on the final code: 492 Python tests (14 focused ran before the last
check), ruff, `git diff --check`, and identical frozen dev and validation frames
and safety results. **Pyright reports 1 error** (`None` not assignable to
`ndarray`, from `_usable` reassigning its typed parameter in
`api/manual_calibration.py`). Fix: assign `_numbers(...)` to a new local name.
The first attempt did not apply and the time limit was reached. 133 web tests,
typecheck and strict demo (46 requests, 0 unexpected) ran before that attempt;
no web file changed. Evidence: `reports/6b17-final/`. Still open: `fit` itself
accepts numeric strings, plus the limits listed below.

## 6B.17 · Calibration safety corrections (history)

Changed only `api/manual_calibration.py` and `tests/test_manual_calibration.py`.
Still isolated, uncommitted and result B. Coverage is unchanged.

- `Propagator(calibration, held, end)` runs `verify` itself and refuses anything
  untrusted. `Calibration` keeps its end, fit clicks and frame size, and
  `verify` refits them so a hand-built or edited matrix is rejected.
- `verify` raises `Rejected` for reused fit names, checks within 4 px of another
  click, the other end, and unknown, non-finite, outside or malformed evidence.
- `project_supported` now requires the matrix. `None` is unknown. Pass
  `calibration.matrix` for a static view. Singular, mirrored or non-finite
  transforms are unknown and end a propagation.

Fresh: 11 focused and 489 Python tests, ruff, pyright, 133 web tests, web
typecheck and strict synthetic demo (45 requests, 1 expected, 0 unexpected).
Against the old module the new tests fail (some only on the new signature;
`reports/6b17-fix/repro-before.txt` shows the old behaviour). The frozen
evidence reproduced identically with a compatibility copy of the harness in
`reports/6b17-fix/`: dev 0.16/0.30 m and 10/153, validation 0.11/0.55 m and
133/169, 0/44 carryover, 0/266 negatives accepted. Frozen checksums 26/26.

Remaining limits: independence is judged by name and pixel distance, so it cannot
detect invented checks or a fit click re-entered 4 px or more away. Static
`project_supported` does not require verification. `Propagator.matrix` still
holds the rejected chain for diagnostics, so use only what `step` returns. The
first frame is not checked to be the keyframe or to match its size. Reference
recording stills were viewed, its motion was not played. No UI changed.

## 6B.17 · Manual pitch calibration (1 January 2027, result B)

**Partial feasibility.** Single-keyframe calibration works on two passages.
Carrying it with the existing camera motion did not meet the targets. Nothing is
connected to the application. New, uncommitted: `api/manual_calibration.py`
(not imported by production) and `tests/test_manual_calibration.py`.

**Baseline reproduced.** 0 calibrated frames in 10,985 across six saved analyses.

**Frozen first** (`reports/6b17/protocol.json`, `landmarks.json`, `frozen.sha`):
dev `first` 15.03-19.02 s, validation `test-3` 42.01-45.01 s. Six fit points per
keyframe, every other visible landmark held out. `test-1` (cup) and `test-2`
(Champions League) excluded. Validation was scored once.

| Held-out error, median / max | Dev | Validation |
|---|---|---|
| Keyframe | 0.16 / 0.30 m (6 points) | 0.11 / 0.55 m (7) |
| Middle check | rejected by gate | 0.17 / 0.64 m (14) |
| End check | rejected by gate | rejected by gate |
| Ungated chain, middle then end | 2.08 / 4.47, 2.45 / 6.15 m | 0.17 / 0.64, 0.38 / 1.58 m |
| Frames accepted by gate | 10 of 153 (6.5%) | 133 of 169 (78.7%) |
| Longest accepted run | 0.17 s | 2.35 s |

Only checked frames are independently verified: 1 on dev and 2 on validation.
Image reprojection at the validation keyframe was 2.5 px median, 22 px max.

**Camera motion is not sufficient.** The partial affine chain drifts past the
2 m median within about 2 s on the dev pan. It stayed inside target on the
validation pan. Dev accepted runs flicker on and off between 15.19 and 15.36 s.

**Safety.** Real cuts and gaps carrying a mapping over: 0 of 44. Close-ups and
other shots accepted by the paint gate: 0 of 266. No mapping shifted by 1 m or
more passed (0 of 92 per shift size); 0.25 and 0.5 m shifts can pass. Rotation
and scale errors were not probed. Synthetic held-out max 0.14 m.

**Reference.** pitch-replay `ad04c01` (MIT) verified; read `calibration.py`,
`homography.py`, `shots.py`, `docs/extract.md`, not run. Useful: leave-one-out
error, two-sided anchors with disagreement as uncertainty, full homography flow,
no propagation across shots. Its one-sided frames carry unknown error.
MatchLens rejects contradictions instead of dropping outliers, requires held-out
agreement, checks painted markings per frame, limits projection to 10 m around
the fit points and keeps the existing affine motion. No code or text copied.

**Before Tactical Studio integration.** A motion model that covers perspective
or more keyframes, tested on new passages; (done later: a held-out pass is now
mandatory in `Propagator`);
stop gate flicker; handle officials (an apparent assistant referee projects onto
the map); decide the effect on keeper roles in `api/track_kits.py`; design the
click editor. Midfield views inspected here offered mostly halfway-line points,
which are collinear. Production integration is not justified yet.

**Foot rings** can proceed independently, anchored at measured image foot points
with a simple flattened ellipse. True ground-plane perspective needs calibration.

**Effort and cost.** 6 fit clicks plus at least 3 check points per keyframe;
10 to 14 points marked per frame here. Human click time not measured. About
2.6 ms per frame (motion 2.1, gate 0.5).

**Checks.** 485 Python and 133 web tests, ruff, pyright, web typecheck pass.
Strict browser on the synthetic demo: exit 0, unexpected 0. Nine pinned baseline
files match. The local evidence viewer reported one aborted `dev.mp4` request on
desktop after both videos played to the end, so its own check exits 1. One AI
annotator, no human check, no unseen footage, nominal pitch size. The reference
recording was sampled and viewed, not played. Evidence: `reports/6b17/index.html`.

## 6B.16 · Identity association during overlap (1 January 2027, CLOSED, rejected)

**Codex's independent findings (reported to this batch, not rerun here).**
Sampled identity changes fell from 6/178 to 2/178, but 103 previously displayed
measurements became hidden, 710 still-visible observations lost team support and
all four pinned gates deteriorated. A synthetic counterexample showed a reclaim
could transfer an opposing player's identity once their initially unknown team
became established. The contested-track defect remains unresolved. The 6B.14 and
6B.16 patches stay archived and unapplied. 6B.13 tracking is unchanged.

**Outcome B. No code change kept.** `api/` and `tests/` match the 6B.13 hashes.

**Diagnosis (traced).** In five of the six 6B.15 changes a new track is born
from a second box on a player who already holds one. When one box remains,
the newborn outbids the established track, 17 to 205 ms after birth. 30 to 38
is different (the box shrank during occlusion) and was not targeted.

**Experiment.** A track born on an established player's box stayed on
probation for 250 ms, and a lone box went back to the established track.
The 250 ms was chosen from the delays on these same passages.

**Measured (16 and 24 px).** ID changes 6/178 to 2/178, strictly adjacent
5/176 to 1/176, affected trajectories 6 to 2, crowded passage 4 to 1. Recall
224/227 unchanged, no confirmed transfer. Correct outfield teams 208 to 207,
unknown 4 to 5. Hidden measurements in the 284 full frames 14 to 17.

**Why rejected.** Across six clips many measurements became hidden with no
shown box covering them, supported team classifications were lost on
unlabelled tracks (mostly goal and test-3), and all four pinned gates
worsened (newly hidden 0 to 27 on first, 5 to 24 on second; reduction 90.35
to 89.47% and 56.52 to 52.17%). All four already failed at baseline.

**Review finding (unfixed).** After a reclaim the newer track marks the
established one as contested, so it skips team votes and colour updates for
about 150 ms. This explains part of the team loss. The rejection does not show
the approach cannot work; the batch allowed one implementation.

**Checks on the candidate.** 485 Python and 133 web tests, ruff and pyright
passed. Strict browser unexpected requests: demo 0, Test-1 6 (baseline 5,
cause not established), Test-2 2, Test-3 4. Reserved passage test-1
8.0-10.5 s, opened after freezing: no association or visibility change, but
it is mostly a close-up and was not labelled, so it proves little.

Evidence is private in `reports/6b16/` (`index.html`, `candidate.patch`,
`results.txt`). Before more association work, decide between one more pass
with the contested defect fixed and hidden measurements as a stop condition,
or moving to pitch calibration.

## 6B.15 · Independent tracking validation (1 January 2027, CLOSED after Codex review)

Validation only. No production code, test or threshold changed. Evidence is local:
`reports/6b15/index.html` (`manifest.json`, `labels.json`, `metrics.json`,
`failures.json`, `results.md`, `score.py`).

**Coverage.** Three passages frozen before tracker output was read, labelled by
Claude from the original frames (one rater, not human verified): `test-3` 5-7 s,
`test-1` 12-14.5 s, `test-3` 42-44 s. 16 frames every 0.5 s, 227 player and keeper
observations, 46 trajectories, 28 official observations. No unseen footage exists;
all three clips were processed before.

**6B.13 results.** Raw and displayed recall 224/227. No duplicate or false boxes
on labelled frames (touchline coaches are boxed, 8 observations, counted apart).
6 identity switches in 178 adjacent pairs, 6 of 46 trajectories fragmented
(4 of 13 in the crowded passage), no ID moved to another player. Team 208 right,
0 wrong, 4 unknown. Keeper shown as keeper 0/12. Officials 22/28 boxed. No
distinct player hidden.

**Codex's corrections (1 January).** The 6/178 are changes between successive
matched samples: 5 of 176 strictly adjacent pairs and 1 of 2 pairs across a
missed sample. "No duplicate" covers only the 16 labelled frames; the full
passages hold 284 frames, 4,712 measurements and 14 hidden measurements. Three
passages from two processed recordings, one AI annotator, no human check and no
unseen footage. Codex reproduced the results at 16 px and 24 px. 6B.15 is closed.

**Confirmed failures.** In 4 switches a second box on the same player starts a new
ID that takes over (`test-1` 69 to 85, 72 to 87, 67 to 92; `test-3` 108 to 150,
which also loses the team). 2 follow occlusion (`test-3` 30 to 38, `test-1` 82 to
90). 2 misses are one box covering two players. A third miss, at the frame edge,
is disputed. The keeper role is only assigned when a pitch position exists
(`api/track_kits.py`), so uncalibrated clips never show a keeper.

**Reused, not rerun.** Strict browser on 6B.13: unexpected demo 0, Test-1 5,
Test-2 2, Test-3 4. Demo and Test-3 ran on the final code; Test-1 and Test-2 ran
before the last guard and were carried over as identical output.
**Rerun now.** 478 Python tests and Ruff pass. All four 95% gate comparisons still
fail with exit 2 (`first` 90.35%, `second` 56.52%). `second` ID 16 is 138/138.

**Recommended next (not approved): identity association.** Stop a box newly born
on an already tracked player from taking over that player's ID, keeping every raw
measurement. Judge it on these labels, the sky-blue 70 to 100 case and the pinned
counters. Change course if a human check overturns these switches, unseen footage
shows misses dominating, or any fix needs a display policy change.

## 6B.14 · Identity through player overlap (1 January 2027, CLOSED, rejected)

Codex reviewed the candidate independently and **rejected** it. No tracking code
changed; HEAD stays at `ab774fa` and 6B.13 remains the approved implementation.

**Cause of first 70 → 100.** At 20.367 s a 0.29-score box around the sky-blue
player and red 7 (72 px high against 52) starts track 100. From 20.425 s the
sky-blue player has no box of their own, and track 100 holds the merged box
until the two separate. Nothing is swapped online; 70 simply ends. The offline
join requires disjoint runs, and these two overlap for two samples.

**Candidate.** An offline handover in `api/association.py`: a newcomer in the
same kit, born as a covering box over an established track that ends within
80 ms, takes back that track's ID after it ends. It keeps 70 up to the
cross-dissolve at about 22.6 s. Red 69, second ID 16, Test-2, measured boxes,
ball readings and cuts are unchanged.

**Why rejected.** It fires 13 times on five clips. The one or two samples left on
each newcomer become too short to show: 14 previously shown boxes are hidden
(each has another shown box inside it) and 1 is newly shown. Pinned counters
worsen: first joins and splits 0 → 4, newly hidden 0 → 5, reduction 90.35% →
90.13%; second joins 4 → 7, splits (f3918f3) 3 → 6 and (44169b4) 2 → 5, newly
hidden 5 → 8. first 236 → 227 is unclear (referee overlap). Any ID-only repair
of this case leaves those duplicate samples hidden, including two at the target.

**Checked on the candidate.** 482 Python and 133 web tests, Ruff, Pyright. Strict
unexpected failures: demo 0, Test-1 5, Test-2 2, Test-3 4, as on 6B.13.
Patch and evidence stay local: `reports/6b14/index.html`, `candidate.patch`.
No unseen footage; Test-1 served as the reserved known passage.

**Codex's added findings.**

- On `goal`, ID 88 to 58 turned 154 shown measurements from supported team B and
  player consensus into unknown, 21.767 to 24.517 s. Consensus also changed on 48
  shown `test-1` and 59 shown `test-3` measurements (unknown to team B). Counts
  reproduced from the saved ledgers on 1 January.
- A synthetic chained handover showed the candidate could pass on an outdated
  parent identity. Its four new tests missed this.
- Geometric containment alone cannot show that two detections are one player.

**Evaluation principle.** Preserve all raw measurements. Distinguish verified
duplicate suppression from hiding a distinct player. Keep reporting both raw and
displayed measurements. No threshold or display policy change is authorized.

`candidate.patch` and the evidence stay local and unchanged. Do not apply the patch.

## 6B.13 · Identity continuity (31 December 2026, development checkpoint)

Codex reviewed the corrected candidate independently and approved it for commit
and push as a development checkpoint. This is not release approval: the limits
and blockers below stand.

**Cause of the Test-2 failure.** A merged box overwrote track 9's height, so the
tight box on white 9 went to stale track 35. Later a track with no history took
the fuller of two boxes on that player.

**Fix.** `Tracks._swallowed` waits 150 ms of consecutive sightings before
accepting a box far taller and wider than the track. `keep_established` moves a
track followed for an unbroken 80 ms from a crop to the full box when a
never-followed track holds it. A crop lies inside the full box, is at most 0.8
of its height and shares its top or bottom. It never takes a box from a track
that fits it better.

**White 9, Test-2 12.3 to 14.1 s**, on the same 66 eligible measured frames:

| | 6B.12 | Corrected 6B.13 |
|---|---|---|
| Measured with ID 9 | 33/66 | 64/66 |
| Displayed with ID 9 | 29/66 | 63/66 |

At 13.933 s ID 9 is measured but hidden by default while ID 35 stays visible.
At 13.925 and 13.958 s ID 35 holds the player alone. Duplicate boxes remain.

**Rejected first candidate.** It swapped to any larger nested box. That added a
lasting switch on `second` (16 to 24 from 3.05 s) and on `first` (69 to 101 near
20.8 s): the larger box there had taken in a neighbour. It also counted split
sightings as one streak. Box and gap counts missed both switches;
`reports/6b13-fix/lasting.py` follows each ID and found them.

**Now.** No change of 10 frames or more from 6B.12 on any of the six clips except
the intended 35 to 9 on Test-2. No measured box lost or gained, no ball change,
no ID across a cut. 478 Python tests, Ruff, Pyright and diff check pass.
On `test-3` there is now no changed association at all.

**Gates.** All four 95% comparisons still fail (exit 2): reduction 90.35% on
`first` and 56.52% on `second`. The `second` counters got worse against both
pinned baselines (6B.12 to 6B.13); `first` is unchanged.

| Baseline | Joins | Splits | Newly hidden |
|---|---|---|---|
| f3918f3 | 2 → 4 | 1 → 3 | 3 → 5 |
| 44169b4 | 2 → 4 | 0 → 2 | 3 → 5 |

The changes correspond to the two exchanges between the full box and its crop
at 3.050 and 3.092 s, where ID 16 now holds the full box.

**Limits.** Inherited from 6B.12: `first` still moves the sky-blue player from
70 to 100 at 20.4 to 21 s. White 9 has duplicate boxes, and ID 35 holds it alone
at 13.925 and 13.958 s. `goal` 21.02 s is unverified. A teammate partly hidden
behind another can look like a crop. Thresholds were chosen with these six
clips in view; no unseen footage. Continuity metrics are unavailable for
`test-3`. Evidence: `reports/6b13-fix/index.html`.

**Review and browser.** A second Claude model reviewed the corrected diff and
found one blocker: a stale established track could take the full box from the
track that had just followed that player. A later focused review found the
first guard missed the case where that newer track had skipped one sample. It
is now a direct cost comparison, reproduced by a failing test first and
confirmed by the same reviewer. Strict browser: demo exit 0; holdouts exit 1 on media
aborts only. Raw/expected/unexpected requests: demo 1/1/0, Test-1 7/2/5, Test-2
4/2/2, Test-3 6/2/4.
After the last change the demo and `test-3` were rerun with the same results;
Test-1 and Test-2 output is byte-identical, so those runs were reused.

## Player visualization decision (not built)

Default marker: team-coloured elliptical foot ring; bounding boxes become a
debug toggle. See ROADMAP.md for the approved detail.

## 6B.12 · Identity through irregular timing (31 December 2026, checkpoint)

Codex completed its independent review and approved 6B.12 as a development
checkpoint; the owner authorised its commit and push. An independent review by a
different Claude model had also found no material problems. This is not a
release: the limits under "Still failing" and "Known failure" stand.

**Cause.** Test-2 is a screen recording whose frame steps jitter in 1/120 s.
`gap_indices` called a step missing footage above 1.5 times the median (25 ms),
so ordinary 42 to 58 ms steps were flagged, and every flag reset tracking. On
identical detections the flags alone took IDs from 75 to 478.

**Fix (corrected after Codex review).** A step the old rule flagged is now
forgiven only if both neighbouring stretches, 30 steps each, show a step that
long is ordinary (upper quartile, at most 1.5 times the median and 50 ms). So it
never adds a reset the old rule lacked. The first version used one quartile for
the whole clip: Codex showed a later 40 ms section hiding a 60 ms drop in 20 ms
footage. A second independent review then showed drops in a short burst vouching
for each other. Both have failing-first tests. The 150 ms reset and visual cuts
are unchanged.

**Limits of the rule.** Jitter and loss can carry identical timestamps; a step
up to 2.25 times the median (never over 75 ms) can be read as jitter. The window
and cap were chosen with the six local clips in view. Where the slow rate is the
clip's majority, a drop in the faster part is judged by the median, as before.

| Test-2 | Before | After |
| --- | ---: | ---: |
| Timing flags | 35 | 1 (58 ms) |
| Track IDs | 478 | 91 |
| IDs first seen on formerly flagged frames | 388 | 16 |
| Shown short returns | 8 | 7 |
| Shown interruptions | 10 | 18 |
| Shown boxes (lost/gained) | | 18 / 139 |

Test-1 flags fall 4 to 0 with identical output. first, second, goal and test-3
get identical flags, so their analysis is unchanged. Ball readings unchanged.
Fresh uploads of the three holdouts match the replayed results exactly.
Interruptions rise because a track that lasts can now have gaps.

**Known failure.** In the Test-2 tackle, white 9 is carried by a second track
(35, born from a one-frame stray box) from about 12.4 to 13.4 s, then returns.
Flag resets used to hide this kind of revival. Identity accuracy is unmeasured;
other revived tracks were judged by eye, one at the frame edge only as probable.

**Re-verified 31 December (second pass).** 579911c and the current rule were
replayed on identical saved detections for all six clips. Only Test-1 and Test-2
flags differ. Across the 34 Test-2 resets removed, 374 of 391 shown boxes keep
their ID (0 of 348 before), and frame inspection found the same person each time.
Test-1 output is identical. Box counts: 3 more measured boxes on Test-2, none
lost. Ball readings identical. All four pinned gates exit 2 with the same short
returns (44 and 10) on both versions. Test-3 continuity metrics cannot be
computed on either version.

**Still failing.** 95% tracking gate. Strict browser check on holdouts:
raw/expected/unexpected 8/2/6, 4/2/2, 6/2/4, exit 1, media cancellations only
(earlier run of the same code 7/2/5, 4/2/2, 5/2/3); synthetic demo exit 0.
459 Python and 133 web tests, Ruff, Pyright, typecheck, build and diff check
pass. Pitch position still unavailable.

**Open test notes from review.** The 30-tick drop in
`test_identity_survives_timing_jitter_but_not_missing_footage` exceeds 150 ms,
so that half would pass without the flag. The mixed-cadence test treats a lone
50 ms step in jittery 25 ms footage as ordinary, which could be one lost frame.
The `gap_indices` docstring describes only the old rule.

**Pitch Replay** `ad04c01` (`extract/shots.py`, `extract/track.py`): cuts come
from picture content, not timestamps; its tracker assumes a steady rate and
resets per shot. We keep that separation; nothing was copied. It offers no
rule for jittered timestamps.

**Next.** Verify CI for the pushed checkpoint, then 6B.13: stale-track revival
in overlaps, stopping for Codex review before any commit.
Evidence (local only): `reports/6b12-close/`, `reports/6b12-final/index.html`; earlier `reports/6b12/`.
Corrected real-clip output is identical to the uncorrected 6B.12 output.

## 6B.11 accepted as a development checkpoint (30 December 2026)

Codex final review accepted 6B.11 and the owner approved committing and pushing
it. This is not a release. **The 95% tracking gate is still not met** (all four
pinned comparisons exit 2; short returns 44 and 10). **The strict browser check
still fails on real recordings** (holdouts: 7/2/5, 4/2/2 and 6/2/4 raw,
expected and unexpected; the last 49 s development run was 5/2/3). Pitch position
is still unavailable on uploaded footage. The sections below record how this
was reached; their "uncommitted" and "awaiting review" notes are historical.
Next approved scope: 6B.12, identity through irregular source timing.

## 6B.11 final correction (before acceptance)

Two faults Codex reproduced are fixed in `api/vision_worker.py`. Lying-box
chains claimed upright IDs one at a time, so detection order chose the winner.
Claims are now collected first; chains claiming one ID on a shared frame each
get a new ID. New IDs follow frame then box position. The lying-box edge check
ignored the top edge; all four edges now reject.

Replayed `first`, `second` and `goal` are byte-identical to corrected 6B.11.
Rerun holdouts 1 and 3 are identical; holdout 2 has the same boxes, teams and
ball, with newly issued lying IDs swapped on 12 records. No saved clip had a
contested claim. 454 Python and 133 web tests, Ruff, Pyright, typecheck, build
and diff check pass. Synthetic demo strict exit 0. **Holdout strict runs still
exit 1** (raw/expected/unexpected 7/2/5, 4/2/2, 6/2/4). The 49 s development
browser run was not repeated. **95% gate still not met** (four exits 2, short
returns 44 and 10, reports identical to before). Evidence: `reports/6b11-fix/`.

The section below is the earlier evaluation on the pre-correction code. Its
open problems still apply.

## 6B.11 verification and three-clip stress test (historical, earlier the same day)

Tracking stayed frozen. Evidence and commands: `reports/6b11-holdout/README.md`
(local only). Waiting for independent Codex review.

**Browser.** `web/tests/strict.js` now gives an automatic upload one 420 s
deadline and no longer retries a failed analysis (`web/tests/readiness.js`).
The strict check still **fails** on all five real recordings: raw/expected/
unexpected 3/2/1 and 5/2/3 (development), 8/2/6, 4/2/2, 6/2/4 (Test-1 to 3).
No HTTP, console or page errors. The three failures on the 49 s clip are
Chrome managing its own media loading; bare Chrome reproduces the same shapes.
A proposed rule in the evidence folder clears both development traces but
leaves 5, 1 and 3 failures on the holdouts. `media-policy.js` is unchanged.
An independent Opus review found no blocking fault in the test changes, and two
in the proposal: it could accept a lookalike reset (since fixed with a test) and
it only fits the two development traces. Do not approve it yet.

**Holdouts.** Wide live play was boxed well and the two shirts separated.
Open, worst first:

1. Pitch position on 0 of 5,972 frames. Calibration needs both penalty areas
   in one view, so the tactical map and Tactical Studio get nothing.
2. Analysis takes 5 to 7 times the clip length (160 to 373 s).
3. Test-2 has 35 source-timing flags (41 to 58 ms steps). Each resets
   tracking: 478 track IDs, and a paused frame in a gap shows no boxes.
4. Ball: none on 1,258 Test-2 frames; 147/1,672 and 717/3,042 elsewhere
   (all frames, including non-play). Cause not isolated.
5. Replays are treated as live play, with loose boxes and missed players.

Also: no inspected frame labels a keeper GK, touchline staff are boxed, and
the diving keeper is missed at 16 s in Test-2. The **95% tracking gate is still not met**: all four
pinned comparisons exit 2 (short returns 44 and 10). Three Barcelona clips do
not show general performance. Identity accuracy is unmeasured.

**Proposed next batch (needs approval):** calibration from a few clicked
landmarks carried by `api/camera_motion.py`, empty where untrusted.

## 6B.11 · Fallen and diving players

Awaiting Codex review 2. Uncommitted.

- **Cause at 4.500 s (goal clip).** RF-DETR found the diving keeper (0.55), but
  `observe` rejected every box with width/height of 1.3 or more. That rule
  dropped 415 strong detections across the three clips, including falls, slide
  tackles and two other keepers, alongside close-up limbs and hoardings.
- **Fix.** A strong wide box is kept when at least four upright players are in
  view and its length is 0.5 to 1.5 times their median height. It gets no shirt
  colour, number or pitch point. Reserve boxes stay upright only. A flat 3.0
  cap was rejected: it admitted 409 of 415, close-ups included.
- **3.017 s is a detector limit.** The keeper is measured in 292 of 307 live
  frames, 40 below the 0.28 strong cut. The score is 0.30, 0.25 and 0.11 at
  frames 150, 166 and 180. No threshold changed and no box was added there.

**Codex review 1: REVISE.** The first version let lying boxes into the upright
association. On the 49 s clip that split ID 22, hid three boxes at frames 835
to 837 and raised ledger short returns from 44 to 47. Switching paths off showed
camera motion caused the hidden boxes and lying-box appearance the extra short
returns. The ID 22 split survived both.

**Correction.** `observe` marks lying boxes. They skip camera motion, tracking,
kit evidence, recovery and ball search, and `attach_lying` adds them at the end.
A chain takes an upright ID only on a unique overlap in an adjacent frame of the
same shot, with that ID absent during the chain; otherwise it gets a new ID.
The first version's ball-search change is no longer needed and was removed.

| 6B.10 → corrected 6B.11 | 49 s | 32 s | Goal |
| --- | ---: | ---: | ---: |
| Frames keeping every 6B.10 record | 1,820/1,820 | 959/959 | 2,234/2,234 |
| Lying boxes added | 125 | 22 | 89 |
| Shown boxes | 28,557 → 28,679 | 16,879 → 16,899 | 10,823 → 10,916 |
| Track IDs | 280 → 285 | 131 → 133 | 196 → 199 |
| Player-view short returns | 51 → 50 | 10 → 10 | 31 → 31 |
| Ledger visible short returns | 44 → 44 | 10 → 10 | not run |
| Ball readings | identical | identical | identical |

**Independent review (another model)** found two faults in the correction, both
fixed with failing tests first. A link could read lying boxes added earlier in
the same pass, so list order settled ambiguous cases. An upright player cut off
by the frame edge looked wide; lying boxes must now stay 1% of frame height
inside the sides and bottom.

**Given up against the first version.** Its joins across a fall or save are
gone where the player returns upright under another ID, as in 6B.10. Lying runs
without a neighbour get their own ID, so track counts rise by 5, 2 and 3.

**Tracking gate: the 95% target is still not met.** The 49 s reduction is back to
90.35%. f3918f3 and 44169b4 exit 2 on both clips. New failure lines against
6B.10 are higher track counts and more filtered brief boxes. The 32 s clip's
three hidden boxes and its joins are 6B.10's own. Nothing relaxed.

**Limits.** All three clips are development footage and no unseen clip exists.
The length margin and link overlap (0.3) were chosen on them. One fallen player
at frame 339 of the 49 s clip is still dropped. Evidence: `reports/6b11/`.

**Checks on the final code.** Ruff, Pyright, 450 Python tests, 128 web tests,
typecheck and `git diff --check` pass.

**Browser check on the 49 s clip: FAILS.** Input
`reports/6b11/after/first/preview.mp4` (SHA-256 `cf4a7a54…`). A local copy of
`strict.js` with a 420 s wait finished the flow: ready after 183 s, controls
pass, no page or console errors. Raw failures 5, expected 2, unexpected 3, exit 1.
- The 120 s timeout is the script's: uploads analyze automatically, so its first
  wait covers the whole analysis. The tracked script is unchanged.
- Unexpected: a second abort on the local blob (`bytes=1048576-`), and two
  preview aborts while still downloading (idle 60 ms and 0 ms; the approved
  pattern needs 1,000 ms). The earlier seek run, on the 32 s clip, had one like
  the latter. No web or serving code changed in 6B.11, so these look unrelated,
  but that is not shown against 6B.10. The policy is unchanged.

**Browser failures reproduced on 6B.10 (tracking frozen).** Same clip, web
build, script and Chrome; only the API's code differed (`ba0f4a0` export).

| Complete run | Ready | Raw | Expected | Unexpected | Exit |
| --- | ---: | ---: | ---: | ---: | ---: |
| 6B.10 | 178 s | 5 | 2 | 3 | 1 |
| Corrected 6B.11 | 177 s | 5 | 2 | 3 | 1 |

The three signatures match, so they predate 6B.11. One earlier 6B.10 run is
invalid: the browser closed at about 139 s, cause unknown.
- `bytes=1048576-` on the blob, about 49 ms old, at upload. The input's index
  (`moov`) is at the end of the file; a second read is dropped after the jump.
- Preview, about 2.2 s old and idle 60 ms: opened during play, dropped at
  "Back 5 seconds" while still downloading.
- Preview, 13 ms old: opened and dropped within that same seek.
- Timeout: `strict.js` line 81 gives uploads 120 s for the whole analysis, so
  the 420 s wait on line 83 is never reached.

**Proposed, not applied; each needs owner approval.**
1. Timeout: with `CLIP`, give line 81 420 s. Failing test: analysis ready at
   130 s must pass; no result by 420 s must still fail.
2. Media policy tests in `media-cancellations.mjs`, failing today: a second
   blob read dropped right after the index jump, and an active preview read
   replaced by a seek. Both must require loaded metadata, no media error and a
   replacement within 100 ms. Without a replacement, a seek or a healthy player
   they stay unexpected. Replacement timing for these three is **not yet
   captured**, and the one-per-resource cap would also need a decision.

Evidence: `reports/6b11/aborts/`. Holdout clips: README read only, not run.

### Proposed upload conditions (planning only, not built)

- **Support:** MP4 or MOV up to 1 GB and 3,600 frames, 720p or better, steady
  main broadcast camera, mostly wide shots, both kits distinct from the grass.
- **Warn:** frequent cuts or close-ups, heavy blur, low light, small players,
  dropped frames, a keeper against netting or boards.
- **Automatic check:** sample about 2 s spread over the clip before the full
  analysis. Report share of frames with a field and four or more upright people,
  median person height, cut rate, sharpness, timing gaps and ball sightings.
  Show these as measured reasons, never as an accuracy score. Set thresholds
  only after labelled clips show which values predict failure.

## 6B.10 · One player, one identity

Codex final review: accepted on 2026-12-30.

- **Cause.** At 11.605 s on the 32 s clip RF-DETR returned one player as a
  head-and-torso box and a legs box. The older rule needs a full box in the
  same frame. The extra box took the ID and the legs started a new one.
- **Fix.** `without_body_crops` also uses the preceding frame's single body.
  Parts must be stacked and span its head and feet. The measured feet box is
  kept. Earlier body size is carried as evidence only, for at most 180 ms.
- **Saved replays.** The old rule reproduces 6B.9 on all three clips. The new
  rule removes one box (32 s clip, IDs 132 to 131) and changes nothing else.
  A live re-encoded 32 s upload kept one ID through the passage.
- **Preview.** Written with its index first, so the player starts in one pass.
- **Media cancellations.** The owner approved a narrow rule:
  `web/tests/media-policy.js`, checked by `media-cancellations.mjs` and used by
  `web/tests/strict.js`. Only Chrome's index jump on a local file and its drop
  of a paused preview download are expected, with matching evidence.
- **Verified.** 443 Python and 128 web tests pass. Strict flow exit 0 on the
  synthetic demo (1 raw, 0 unexpected) and the 32 s clip (2 raw, 0 unexpected).
  An injected connection reset exits 1.
- **Outstanding: the 95% tracking gate is not met.** f3918f3 and 44169b4 exit 2
  on the 49 s and 32 s clips, with no short-return gain. Not relaxed.
- **Limits.** Not covered: a split after a partial box, side-by-side fragments,
  a split with no preceding body, or one lasting over 180 ms. Persistence is
  tested synthetically only, as is the seek-triggered cancellation window. Two
  stacked same-kit players seen as one box can still be merged for up to 180 ms.
  `strict.js` is not in CI.

## 6B.9 · Goal clip end to end, and a ball ring that is measured

- **Goal clip.** An owner-supplied 40 s clip ran through the real upload page
  and the full analysis. It is the third development clip.
- **Ball.** YOLOX sightings teach the ball's colour, then a full-clip pass looks
  for that colour on turf. Every ring is a measured spot with support in nearby
  frames. Nothing is interpolated. The page says "colour match" for these.
- **Recording cadence.** Repeating 33 ms steps in a 60 fps recording no longer
  count as gaps. Rare steps, steps over 50 ms and steps over twice the usual
  one still do.
- **Repeated player box.** A second box on a lone player's lower body is
  removed. This fixes 21.242 s on the 32 s clip, open since 6B.8.

| RF-DETR, before → after | Goal clip | 49 s | 32 s |
| --- | ---: | ---: | ---: |
| Labelled ball positions within 6 px | 0/31 → 20/31 | 0/14 → 10/14 | 1/14 → 12/14 |
| Labelled positions with a wrong ring | 1 → 0 | 0 → 0 | 0 → 0 |
| Frames with a ball | 66 → 806 | 0 → 1,014 | 45 → 566 |
| Timing resets | 162 → 1 | 1 → 1 | 0 → 0 |
| Track IDs | 1,086 → 196 | 280 → 280 | 133 → 132 |
| Visible short returns | 9 → 25 | 44 → 44 | 10 → 10 |

On the goal clip, live play (0–5.1 s) went from 0 to 11 of 16 labelled
positions and replays (18–38 s) from 0 to 9 of 15. The celebrations
(5.1–18 s, 725 frames) have no boxes and no rings. Short returns rose there
because 162 resets used to end tracks before they could return.

210 rings sampled across the three clips were all on the ball. That sample and
the labels come from the clips used for development.

**Tracking gate: not passed.** Against 6B.8 it reports three removed boxes (one
on the 49 s clip, two on the 32 s clip), one identity join and no short-return
improvement. All three were viewed and are second boxes on one player. The
join is that player at 21.242 s keeping one ID. The gate was not relaxed.

**Open issues**
- The ball is lost from 3.017 s, before the goal line. It smears into the
  painted line and boards, then sits behind the net. The ring stops there.
- The ball is also missing at 2.250 s and in the net at 4.0–4.75 s.
- At 11.605 s on the 32 s clip one player still has two boxes, head and torso
  plus body. The new rule only covers a lower-body box.
- The goalkeeper has no box at 3.017 s and 4.5 s on the goal clip.
- A recording that loses single frames regularly looks like a cadence. Those
  losses would not be flagged, though frame times stay exact.
- With no confident ball sighting in a clip, the older per-frame ball check is
  used, which can show a single-frame ring.
- No clip outside development has been checked.

## 6B.8 · A label on every player, and camera cuts from pixels alone

- **Labels.** Every box has one: team code, GK, REF, **?** for an unsure shirt,
  or A/B when the fixture is unverified. Phones included. Crowded labels nudge
  sideways, then go one row up or below the box. They no longer fade out.
- **Camera cuts.** A new pixel rule runs beside the old one, so it no longer
  matters which person detector runs. It adds four cuts on the two clips, all
  real switches, including 11.130 s which RF-DETR had missed. Boxes and ball
  readings were identical in every frame.
- **RF-DETR default on one Mac.** `python -m api` reads the ignored
  `data/local/detector.env`. CI and fresh checkouts stay on YOLOX.

**Verified.** Ruff and Pyright clean, 416 Python tests, 121 web tests, build.
Separate code and on-screen reviews by another model.

**Tracking gate did not run to completion.** The pinned gate requires identical
cut flags and stops with "Timeline mismatch" (frames 341 and 226). It was not
loosened. A diagnostic with only those flags restored found 0 newly hidden
boxes, 0 joins, 0 splits and unchanged visible short returns (82 and 23).

**Held labels.** A label now moves only when blocked and returns above its
player after 600 ms of free space, worked out from the whole timeline so that
seeking matches playback. With RF-DETR on the two clips, spot changes fell from
1.37–1.46% to 0.54–0.67% of desktop frame steps and from 2.75–2.98% to
1.16–1.31% on phone; flip-backs within 250 ms went from 58–294 per clip and
screen size to 0–5. The footage browser journey passes.

**Open issues**
- Phone crowds can still overlap labels (17.3 s goalmouth, 49 s clip).
- Labels name teams, not players. One full-resolution frame had 3 of 18 shirt
  numbers clearly readable and about 4 partly; analysis uses a 720p preview.
- The repeated RF-DETR box at 21.242 s (32 s clip) stays: nested boxes are
  usually two real players, so a removal rule would hide people.
- The cut thresholds were chosen on the same two clips they were checked on. A
  camera flash could reset tracks. A third permitted clip is needed.
- The 49 s clip's broadcast watermark reads 2026/27, but the saved fixture is
  2025-08-17, 2025/26. The owner should confirm the fixture.

**Next, not started (needs the owner's go-ahead per batch)**
1. Run an owner-supplied goal clip end to end and record what fails. The ball
   was found in 0 of 1,820 frames on the 49 s clip.
2. Click-to-calibrate: the user marks pitch landmarks on a frame and existing
   camera motion carries them, so footage can feed a top-down view. The idea
   follows [pitch-replay](docs/REFERENCE-PITCH-REPLAY.md), a guide, not code to copy.
3. Connect that view to the Tactical Studio, then the V2.5 readiness checks.

## 6B.7 · RF-DETR Medium for people, YOLOX for the ball

RF-DETR Medium is now selectable for player, official and keeper boxes.
**YOLOX stays the default.** Ball observations still come only from YOLOX and
were identical in every frame of both clips. Person pairs at IoU ≥ 0.70 are
suppressed, a standard NMS cut chosen after viewing all such episodes on
these two development clips. Lower overlaps include real players in contact.

Both detectors ran through `api.vision_worker` on identical frames: a CRF 18
preview of the 49 s clip and the existing preview of the unverified 32 s
clip, whose original was not available.

| YOLOX → RF-DETR people | 49 s | Unverified 32 s |
| --- | ---: | ---: |
| Labelled people matched, four frames | 54/63 → 63/63 | Unlabelled |
| Raw short returns | 143 → 97 | 42 → 18 |
| Ledger visible short returns | 64 → 44 | 23 → 10 |
| Measured-only short returns in the player | 65 → 51 | 24 → 10 |
| Shown boxes | 25,620 → 28,557 | 16,082 → 16,882 |
| YOLOX shown boxes with no RF-DETR box (IoU ≥ 0.3) | 651 | 99 |
| Shown pairs at IoU ≥ 0.45 | 0 → 166 | 0 → 54 |
| Shown pairs at IoU ≥ 0.70 | 0 → 0 | 0 → 0 |
| Accepted ball frames | 0 → 0 | 45 → 45 |
| Flagged cuts | 3 → 3 | 2 → 1 |

Detector median on the Apple M5 Pro: YOLOX 49.8/49.9 ms on the CPU;
RF-DETR on MPS plus YOLOX 74.6/74.1 ms. Whole-worker wall time rose from
109 to 157 s and from 58 to 85 s.

Why it is not the default:

- It loses real people YOLOX shows, including an assistant referee, a
  goalkeeper on the ground, a referee and a player on the ground. Many of the
  651 boxes on the first clip are instead a club crest or one box over two
  people, both YOLOX errors. The split has not been counted or labelled.
- One player is still boxed twice at 21.242 s on the second clip.
- It misses the hard cut at 11.130 s there, and one track ID appears on both
  sides of it. Cut detection partly depends on person boxes.

Weak-box recoveries fell from 628 to 169 and from 84 to 19. More strong boxes
may explain it, or the 0.70 cut leaving two weak copies that block a unique
match. This was not measured.

The overlap pairs include real players in contact, such as the pair separated
at 27.683 s, so that row is an upper bound on duplicates.

The YOLOX path is unchanged: against `b1e6583` ledgers the gate reports 0
newly hidden, joins or splits on both clips and identical counts. It still
exits 1 on both: no improvement and below 95%, and on the first clip two
visible flashes. The 32 s clip is now judged against its own pinned count of
23, not the other clip's 456. The gate cannot compare two detectors: it exits 2 with
`Measurements changed or missing at frame 0`.

Next: label people in the windows where the detectors disagree, make cut
detection independent of the person detector, and test more permitted
broadcasts before reconsidering the default.

## 6B.6 · Multi-clip quality and kit separation

Keep YOLOX as the default. Both test clips, source crops, private review
material, optional weights and rendered proof stay outside Git. The 32 s
job is unverified. It supplied a preview, not independent labels or the
original upload. These results do not establish multi-broadcast accuracy.

The player uses fixed cyan and pink outlines, amber for confirmed keepers
and slate for officials and unknowns. A single gold ring uses the detected
ball centre and size. Missing samples stay empty. The existing glass
controls, timing and selection widths are unchanged.

Online association and weak recovery still use the original colour hints.
Using Lab there changed which weak measurements were accepted. Instead,
classify reliable torso samples in CIELAB for the offline vote. Require
at least 10 ΔE76 separation and a 10-unit margin over the runner-up.
The split begins at the first reading of a sustained conflict supported by
90 confidence-weighted milliseconds. A competing swatch can block a vote.
On the saved first clip, ID 13 splits at 0.992 s, ID 8 at 7.525 s and
ID 66 at 17.358 and 17.658 s. These boundaries need identity labels.

| Same preview, 1d9c360 → 6B.6 | 49 s | Unverified 32 s |
| --- | ---: | ---: |
| Original + recovered rectangles, unchanged | 25,151 + 607 | 16,117 + 84 |
| Raw short returns | 157 → 157 | 42 → 42 |
| Historical ledger short returns | 82 → 82 | 22 → 23 |
| Measured-only short returns in the player | 84 → 84 | 23 → 24 |
| Filtered measurements | 294 → 294 | 121 → 119 |
| Neutral outlines, including officials | 3,414 → 3,237 | 4,907 → 1,723 |
| Consecutive same-ID colour changes | 0 → 0 | 0 → 0 |
| Accepted ball frames | 0 / 1,820 | 45 / 959 |

The pinned gate against 1d9c360 exits 1. Reduction is 82.02%, unchanged from
the baseline and below 95%, so 6B.6 claims no short-gap improvement. Two
new visible short runs are split pieces at 17.658 and 39.292 s. Six original
IDs split, with seven new boundaries and no joins. On clip two, 12 IDs split
with 14 boundaries and no joins. No measurement shown by 1d9c360 is newly
hidden on either clip. A split or an abstaining vote no longer hides or fades
a supported box; a short fragment with no vote and no raw shirt reading stays
hidden. Split IDs reset
colour comparisons. Zero flips cannot establish correct ownership. The
striped shirt at 9.8 s remains neutral. No goalkeeper was confirmed on
either clip. The synthetic minute retained 60 ID switches and 89/105
same-ID returns after prolonged gaps.

### Preview audit

The available 4096 × 2648 H.264 source averaged 127.16 Mb/s. Source CRF
was unknown. After removing the stable borders, both silent previews were
1280 × 722 with all 1,820 timestamps preserved. CRF 23 → 18 raised the
rate from 2.25 to 4.61 Mb/s and size from 13.83 to 28.29 MB. Against 91
equally scaled source samples, mean luma PSNR rose from 41.49 to 44.97 dB.
At 1920-wide playback the gain was just 0.22 dB. The 1280 limit remains.
The encoder now limits rate to 15 Mb/s with a 15 Mb buffer. The 128 MiB
file budget still applies. The fresh upload had 25,297 original detections,
628 weak recoveries and 64 measured-only short returns. Its different
input pixels preclude using it as a fixed-ledger comparison.

### Optional RF-DETR Medium trial

The isolated Apache-2.0 Medium benchmark used 576 px, FP32 TorchScript
and batch one on MPS. YOLOX ran on the CPU. Times are median detector
latency, excluding video decode and tracking. Both used identical saved
previews. The CLI replay matched all raw Medium detections on both clips.

| YOLOX → Medium | 49 s | Unverified 32 s |
| --- | ---: | ---: |
| Raw player centres on four labelled frames | 50/63 → 63/63 | Unlabelled |
| Raw ball centres on those frames | 0/4 → 3/4 | Unlabelled |
| Raw ball proposal frames | 107 → 1,498 | 81 → 889 |
| Accepted ball frames | 0 → 1,121 | 45 → 790 |
| Median ms per frame | 49.36 → 18.49 | 52.16 → 18.27 |
| Frames with strong person pairs at IoU ≥ 0.45 | 3 → 262 | 2 → 125 |
| Raw / historical ledger short returns | 157 / 82 → 102 / 49 | 42 / 23 → 20 / 12 |
| Measured-only short returns | 84 → 55 | 24 → 12 |

Different detector rectangles preclude a strict paired gate. Medium
separated the player and official at 13.492 s and pairs at 22.092,
22.125, 23.958 and 39.325 s. At 42.992 and 43.592 s it returned three
and two strong boxes where YOLOX had none. On clip two it separated
players at 27.683 s but duplicated a player at 21.242 s. Overlap counts
include duplicates. Ball proposals included the cursor and pitch markings.
None of 1,171 Medium ball detections matched on the synthetic minute.
Keep both the model and its dependencies out of production and CI.

Next, independently label split boundaries, failures in the overlap and
pan windows, and ball false positives on additional permitted broadcasts.
The owner’s unverified upload does not replace the four independently
permitted validation clips. No automatic player identification or goal
detection was added.

## Unverified clip preview

The fixture list offers **Unverified clip (tracking preview only)**, sent as
`fixture=unverified`. The server attaches fixed neutral metadata (HOME and
AWAY, no league, season or date) without any lookup. Kit labels stay Kit A
and Kit B even if a scoreboard is read. Verified fixtures, API-Football and
the catalogue are unchanged.

Open: the badge sits in the card heading, so fullscreen does not show it.
Tracking accuracy on the second clip remains unlabelled. The
top-five-league rule still applies to production use.

## Historical broadcast overlay cleanup

Rendering only. CV code, tracking data and measured rectangles are
unchanged.

- Outlines are the measured box with a constant 1 px screen stroke (2 px
  when selected). Corner padding and the circle, square and diamond glyphs
  are gone.
- Pills are sized in screen pixels. Priority is selected, confirmed number,
  GK/REF, then club code. Covered pills fade out. Below 710 px of player
  width the club codes are hidden.
- Officials and unsupported tracks are grey. A swatch with any official
  vote is grey on every track, unless a track is voted goalkeeper. Other
  measured distinct shirts keep their colour. The local broadcast has no
  verified goalkeeper role, so it never shows GK.
- The video no longer draws dashed gap estimates (10 on the local clip).
  `continuity()` still computes them for the tracking ledger. The pitch
  map keeps its shapes.
- Recovered low-confidence samples dim to 65% with a 125 ms ramp.

Open: README and VISUAL-STANDARD still describe dashed estimates and the
diamond on the video. Dark swatches are faint on grass. Official votes come
and go between tracks, so the REF pill can too. Detector misses and merged
bodies are unchanged.

## 6B.5 · Offline tracking and kit evidence

**Continuity gate failed.** Compared with `5b58ee8`, the default overlay
shows 82 short interruptions, up from 68. The reduction from 456 is now
82.0175%, down from 85.0877%. Meeting 95% requires at most 22. Treat this
as development work pending further validation.

YOLOX remains the only real footage detector. The tracker fits a robust
affine transform to masked pitch features, with a formation fallback.
In 1,647 tracking frames, 1,636 used pitch features, five used formation
translation and six used no transform. The 39–44 s pan used pitch features
on 198 of 202 frames.
It uses linear assignment on strong detections, torso appearance and up to
two seconds of inactive memory. Ten unambiguous, non-overlapping links were
made offline on the local broadcast. The second assignment uses measured
weak candidates with strong support on both sides. A stitch alone cannot
authorize weak recovery. Cuts and source gaps reset association. Tracklet
votes use elapsed time and confidence. Raw observations remain available
for inspection. Liquid Glass and box smoothing are unchanged.

| Same 49.058 s local input | 5b58ee8 | 6B.5 | Football trial on 6B.5 |
| --- | ---: | ---: | ---: |
| Short gaps before recovery | 403 | 387 | 283 |
| Short gaps after recovery | 193 | 157 | 206 |
| Visible short gaps | 68 | 82 | 73 |
| Visible gaps of all durations | 147 | 174 | 158 |
| Filtered measurements | 440 | 294 | 718 |
| Measurements shown | 25,155 | 25,464 | 29,150 |
| Separate display estimates | 10 | 10 | 31 |
| Adjacent same-ID colour changes | 191 | 0 | 0 |
| Neutral display marks | 965 | 1,885 | 1,179 |
| Mean centre deviation | 0.273 px | 0.288 px | 0.277 px |
| Matched centres on four labelled frames | 53/63 | 53/63 | 63/63 |

All 25,151 original YOLOX rectangles and 1,820 frame times are intact.
Of 444 earlier weak detections, 439 remain and 168 more are accepted.
Every weak observation matches a saved low-confidence proposal on its
source frame. No ID repeats within a frame or crosses a cut or source gap.
The strict gate rejects the changed set with exit 2 and now emits
diagnostics on rejection. Fifteen previously displayed measurements are
absent from the default view, including five omitted weak detections.
The ID mapping on common boxes has 88 joins and 79 splits. Continuous
independent labels are needed to tell corrections from errors.

Of the 82 short returns, 42 persist, 29 touch a previously filtered box,
seven reconnect different IDs and four span formerly occupied intervals.
With weak recovery and stitching but without fragment rescue, there are
61 visible short gaps and 353 filtered boxes. Showing 59 additional
measurements exposes 21 more short gaps. Without weak recovery the new
tracker shows 128 short gaps. Avoid reducing the count by hiding people.

- **13.46–13.83 s** · The blue player keeps ID 73 across the overlap
  instead of changing from 82 to 96. A merged detection still covers the
  player and official at 13.492 s. The missing player remains absent.
- **22–24 s** · Nine short returns. Merged observations at 22.092 and
  22.125 s form a filtered fragment. Another pair merges at 23.958 s.
  Both measured players are visible by 24.008 s.
- **39–44 s** · Four short returns at 39.325, 42.675, 42.958 and 43.658 s.
  Touchline overlap, a source gap at 42.333 s and weak-only proposals
  during the pan at 42.992 and 43.592 s remain limiting factors.

The labelled synthetic minute improved from 162 to 60 ID switches.
Same-ID returns after more than 400 ms rose from 3/105 to 89/105.
There were 23,268 matches from 26,400 labels. Adjacent same-ID role
changes are zero by construction for strong observations. Earlier output
had no role field. Abstention is allowed and the role and colour results
measure consistency only. No goalkeeper was confirmed on this broadcast.

A manual check exposed a majority vote assigning blue to a red player
at 0.000–0.808 s. Track 13 follows different players through the overlap.
Sustained opposing evidence now leaves that track segment and two others
neutral throughout. This increases neutral marks from 755 in the first 6B.5 run
to 1,885. The identity exchange remains unresolved. On 35 other strong
measurements the vote still differs from the local team reading. The raw
reading remains available. No ID, detection, estimate or gap count changed
in this follow-up.

The 6B.5 recommendation was to split a tracklet at a sustained
kit-colour conflict boundary and vote each side separately, instead of
neutralising the whole track. Pursue it alongside a permissively licensed
football detector upgrade. The original guard checked only team winners. See 6B.6 above for the
updated swatch guard and split results.

Replaying saved people proposals from the AGPL-3.0 football model reduced
visible short interruptions by nine relative to current YOLOX. It also
filtered 424 more measurements. The experiment excludes ball tracking.
On 40 warm inputs, median forward time on the development Mac was 124.43 ms
for OpenCV DNN, 76.45 ms for ONNX Runtime CPU and 15.42 ms for Core ML
with CPU fallback. Load plus first inference took 326, 186 and 2,060 ms
respectively. Counts agreed, but box equivalence was not tested. Neither
the candidate nor ONNX Runtime was added to production.

### Reproduction and review

Install the updated video requirements including SciPy. The local
`5b58ee8` ledger matches the pinned 6B.4 digest. Keep all recordings,
worker results, ledgers and renders in private storage.

```sh
PYTHONPATH=. .venv/bin/python tests/tracking_matrix.py
node --no-warnings web/tests/tracking-ledger.mjs reports/6b5/result.json > reports/6b5/result-ledger.json
.venv/bin/python tests/tracking_gate.py --baseline reports/6b5/5b58ee8.json reports/6b5/result-ledger.json --historical-short 456 --min-reduction 0.95
```

Claude Opus 5.5 reviewed the scoped diff and aggregate metrics against
`5b58ee8`. Follow-up changes guard against opposing-kit joins, weak
recovery at stitches, out-of-bounds torso crops and fragments confirming
each other. Offline linking compares only temporally eligible endpoints.
The decoder limits analysis to 60 seconds and 3,600 frames.

Ruff, Pyright, 387 Python tests, TypeScript, 105 Node tests, production
build and synthetic browser flow passed. The matrix passes 13/13 online
and after stitching, including 500 ms disappearance and 450 ms crossing.
The live upload reproduced the replay on all 1,820 frames. Full Chrome
playback before the final kit guard sampled 1,434 distinct times with
zero stale marks or ID or kit disagreements against the display ledger. Raw seeking, recovered box
selection and Chrome and WebKit checks at five widths passed. Open the
ignored local report at `reports/6b5/index.html` for both full comparisons,
quarter-speed clips, gate JSON and the 82 timestamps. Browser captures
align approximately. The diagnostic render preserves source timing.

Before release, obtain independent ID and role labels around the remaining
merges and verify the four additional permitted broadcasts pending owner
supply. One broadcast plus synthetic variation tests cannot establish
generalization. Video experience, release and interview prep remain later work.

## 6B.4 · Detector ceiling and continuity checks

**The 95% target remains open.** Replaying the same 49.058 s source reproduced
the `f4fd004` ledger exactly. All 1,820 source times and 25,151 original
rectangles are unchanged. They have 403 short interruptions before recovery,
193 with 444 additional low-confidence observations and 68 in the default
view with 10 separate estimates. That is 85.0877% below the historical 456.
The target allows 22. Local display analysis measured 0.273 px mean centre
deviation from time-weighted neighbouring centres on 24,421 measured triples.
No changes to inference, association, smoothing or Liquid Glass.

The historical count uses the 6B.1 default view, including guides. Count a
return within 100 ms of the first missing sample. Cuts, source gaps and
empty source frames reset the count. This misses permanent identity losses.

### Where the measurements fail

- **13.46–13.83 s** · At 13.492 s YOLOX gives one strong box for a
  player and an official. The player returns with a different identity.
- **22–24 s** · One strong box spans two people at 22.092 and 22.125 s.
  The short merged run is hidden. The broadcast dissolves at 22.692 s.
  Another merge at 23.958 s precedes a separate measured player that
  the confirmation rule hides at 24.008 s.
- **39–44 s** · A player and touchline official share a detection at
  39.325 s and split at 39.358 s. The source flags a gap at 42.333 s.
  During the pan only weak proposals cover the affected group at 42.992
  and 43.592 s, even before non-maximum suppression. Keep the gap reset.

| Window | Strong after NMS | Tracked incl. recovery | Shown | Short returns starting here |
| --- | ---: | ---: | ---: | ---: |
| 13.46–13.83 s | 247 | 251 | 248 | 0 |
| 22–24 s | 1,256 | 1,285 | 1,229 | 7 |
| 39–44 s | 2,661 | 2,709 | 2,683 | 5 |

The tracker also applies field and shape checks. It accepted 4, 32 and
49 additional weak boxes respectively. No estimates appeared in these windows.

All 440 filtered observations belonged to runs under 90 ms. Of those,
277 also lacked three original observations. Seven were recovered boxes.
All 191 adjacent same-ID colour changes involved unknown, 98 entering and
93 leaving. The unknown side showed ambiguous palette distance (74), hue
disagreement (48), neither kit close enough (34), low chroma (14), recovery
boundaries (8), weak torso coverage (6), too few non-grass pixels (5) or
the web guard after a distinct shirt (2). These are evidence states.
They do not establish that every hidden box was a player or every kit correct.

### Exploratory detector comparison on the same frames

The raw merges triggered the stop rule. No tracker patch or detector swap.
The local experiment used the [football ONNX model](https://huggingface.co/boxerab/gst-python-ml-football)
at revision `6ff6c36` (model card lists AGPL-3.0, 101.5 MB weights).
OpenCV DNN used four CPU threads, 640-square RGB inputs, each model's
preprocessing, a 0.28 person threshold and 0.45 NMS. The candidate supplied
people only, including officials and keepers, to the unchanged tracking path.
No weights or footage are distributed. Review licensing before adoption.

| Measure | YOLOX | Football ONNX experiment |
| --- | ---: | ---: |
| Median detector time per frame | 49.36 ms | 131.09 ms |
| Raw centre matches on four labelled frames | 50/63 | 62/63 |
| Centre matches after tracking and recovery | 53/63 | 63/63 |
| Short interruptions before display processing | 193 | 258 |
| Short interruptions in the default view | 68 | 65 |
| Filtered measurements | 440 | 812 |
| Adjacent colour changes | 191 | 365 |

Both detectors had seven unmatched strong predictions on the labelled
frames. Labels exclude officials. The candidate separates the first two
pairs but calls the official a player at 13.492 s and misses a runner at
42.992 s. Different observations make its display count ineligible for
the continuity gate. Four frames cannot establish broadcast accuracy.

### Reproduction and next scope

Use Python 3.13, the video dependencies and Node 24+. Generate default-view ledgers with
`node web/tests/tracking-ledger.mjs <worker-result>`, redirecting output to
separate files under ignored `reports/`. Keep ledgers private. The saved
`f4fd004` ledger SHA-256 is
`2feeedbf85ce274ab0e3d107349c7806a3c28d94244dfc821a7333d0b3a4851d`.

```sh
python tests/tracking_gate.py --baseline reports/6b4/f4fd004.json reports/6b4/after.json --historical-short 456 --min-reduction 0.95
PYTHONPATH=. python tests/tracking_matrix.py
```

Both strict checks exit 1. The scripted detector isolates association.
Eleven cases pass, including scale and rate changes, pan and zoom, similar
kits, changing contrast and a hard cut. The player gets a new ID at 800 ms
after a 500 ms absence and at 850 ms after a 450 ms merge with an official.
On the independent synthetic upload minute, 162 identity changes remain.
Only 3 of 105 returns more than 400 ms after the first unmatched sample
retain identity. This measures missing matches, including detector errors.

Claude Opus 5.5 independently reviewed the scoped diff and aggregate gate
output. Private crops stayed local. Review led to a pinned baseline and
minimum target, exact comparison of recovered boxes, and checks for hidden
measurements and identity joins or splits. Reassociation requires independent
labels before it can earn credit. The portable suite checks the scoring logic.
With video dependencies it also runs the 11 variation cases. The strict
matrix command requires those dependencies and includes both occlusion failures.

After review, 357 local Python tests and 100 Node checks passed, along with
Ruff, Pyright, TypeScript and synthetic browser playback. Full Chrome playback
sampled 1,422 distinct times without stale marks or disagreements with the
prepared ID and team codes. This verifies display wiring only. The live job
matched the new run across all 1,820 frames. The local report and both full
videos plus the three quarter-speed excerpts are under ignored `reports/6b4/`.

Next evaluate player separation and role accuracy with independent labels
before attempting re-identification. Four more permitted broadcasts are
pending owner supply. Video experience, release and interview work remain
separate.

## 6B.3 · Tracking stabilization

**The 95% display target remains open.** On the same authorized 49.058 s
recording, 68 short display interruptions remain. The historical baseline
was 456, so 95% requires at most 22. A short interruption means an ID
returns within 100 ms of the first missing sample. Reset at a cut, flagged
gap or empty source frame. This misses permanent losses and identity swaps.

| Same broadcast | 6B.2 | 6B.3 |
| --- | ---: | ---: |
| Short interruptions before display processing | 397 | 193 |
| Short interruptions in the default view | 78 | 68 |
| Visible measured boxes | 24,535 | 25,155 |
| Measured boxes filtered by default | 616 | 440 |
| Dashed estimates | 179 | 10 |
| Isolated single-sample appearances in default view | 0 | 0 |
| Adjacent same-ID colour changes, including unknown | 260 | 191 |
| Mean displayed centre deviation from neighbouring samples | 0.287 px | 0.273 px |

Compared with `b15e6bb`, all 1,820 source times, cuts, gaps and 25,151
original rectangles, scores and pitch values match. The worker recovered
444 additional low-confidence detector boxes. Of these, 437 appear by
default. Among the original boxes, 211 became visible and 28 previously
visible ones were filtered. Use **Show raw detections** to inspect all
accepted measurements. Lower jitter alone cannot establish accuracy.

Four labelled frames matched 53 of 63 people, up from 50. Of 51 matched
outfield players, 47 showed the expected kit, two were unknown, one was
filtered and one showed a different swatch. Both keeper samples retained
distinct colours. The broadcast still lacks ball and pitch calibration.

### Changes and checks

- The worker checks shared motion before declaring a formation jump,
  repairs competing fresh assignments and guards against oversized
  merged detections taking a known shirt. Existing cut and gap resets stay.
- A weaker YOLOX box needs turf nearby, a unique fit between observations
  and consistent motion and size. Recovery never seeds a track or votes for
  a shirt. Selecting one identifies it as low confidence. Whole-interval
  kit checks prevent a colour appearing only in the middle of a dropout.
- Claude Opus 5.5 independently reviewed scoped code and rechecked fixes
  for moving formations, recovery, kit evidence and confirmation. Tests
  included 344 local Python checks (five local draft checks outside the
  commit), 98 web tests, five release fixtures, Ruff, Pyright, TypeScript,
  production build, Chrome, Playwright WebKit and both Bundesliga halves.
  Full Chrome playback sampled 1,461 distinct broadcast times without
  stale marks or ID or team-code mismatches against the prepared timeline.
  Chrome reported the end at a paused seek to 49.025 s and cleared marks.
  Seeking back to zero restored them. Physical phones remain unverified.

### Independent synthetic comparison

![Synthetic diagnostic at 14 seconds with 15 visible detections before and 20 after](docs/proof/6b3-tracking.jpg)

The diagnostic uses the **upload model** on the same synthetic minute,
with full-opacity outlines and temporary IDs. At an 8 px foot tolerance,
one-to-one matches rose from 22,112 to 22,791 of 26,400 labels. Unmatched
detections rose from 209 to 216. ID switches fell from 172 to 162, with
127 switches after absence in both runs. At 4.55 s only 15 players
matched. The separate demo detector still matched 26,376 labels and
changed one ID on return at 35.05 s. The 4 s pan and 7 s transformed
demo checks produced unchanged observation files.

### Remaining failures and next scope

- The opening eight seconds still have 11 short display gaps. At
  13.46–13.83 s the player and official merge. The player returns with
  a new ID. At 22.09–22.69 s merged bodies break continuity, and at
  24.008 s one measured player is still filtered.
- At 28.36–29.03 s and 32.13–32.89 s, boards attracted false detections.
  The turf check rejected the weak additions there. Strong detections
  remain available and green signage can still fool the check. Inspect
  the touchline near 39.36 s and the fast pan at 43.06–43.63 s.
- Next tracking work should validate merges and returning players on
  additional permitted broadcasts with independent identity labels.
  Four more recordings are needed for the planned five-clip check.
  Video experience, release and interview preparation remain separate.

## Pause after 6B.2

The GitHub tour features fresh, high-resolution synthetic captures of both
studios. The development checkout and stable V2 README explain how to try
the web demo. No new engineering batch has started.

Keep two priorities together in the next approved work.

1. Improve tracking through overlapping players and fast pans. Score
   missed players and identity changes alongside flashing. Do not satisfy
   the continuity target by hiding real observations.
2. Test with first-time viewers on desktop and mobile. Without coaching,
   can they find a match, run a demo, select a player, interpret the
   colours and dashed boxes, recover from missing data and return to the
   match list? Record where they hesitate. Use plain language and keep
   advanced diagnostics optional.

## 6B.2 · Player tracking checkpoint

Based on `49f2e9b`. The focus is player continuity. The [visual standard](docs/VISUAL-STANDARD.md)
includes synthetic desktop and phone screenshots. Use a fresh upload to
run the new association code. Check **Show raw detections** for omissions.

- The worker estimates common image motion from compatible person boxes,
  rebases recent track memory and penalizes stale and poorly sized matches.
  This is a heuristic. Coordinated runs can look like camera movement.
- The player confirms sustained tracks before drawing them, smooths label
  clearance using neighbouring timestamps and uses thin outlines. Short
  bridges require consistent anchors and stay out of the pitch map,
  selection and statistics. No trajectory crosses a flagged cut or gap.
- Two specialists covered association and overlay rendering. Claude Opus
  5.5 reviewed the scoped code. Fixed fast-pan suppression, bounded
  repeat fades and replaced repeated label scans with a linear cursor.
  Chrome and Playwright WebKit verified clicks through the separate SVG
  hit layer. A focused test now guards against an official crossing a
  player and recolouring the earlier track.

### Evidence and limitations

One authorized 49.058 s recording, reprocessed from source. The 1,820
timestamps and 25,151 measured person rectangles match 6B.1. Of those
rectangles, 24,535 appear in the default view and 616 are filtered.
The overlay adds 179 dashed estimates. Raw short interruptions fell from
464 to 397. Including display filtering and estimates they fell from
456 to 78 (83%, below the proposed 95% reduction). Count a short
interruption when a displayed ID returns within 100 ms of the first
missing sample in the same shot. Reset at a cut, flagged gap or empty
source frame. Isolated single-sample appearances fell from 216 to zero
on this timeline. These counts cannot establish identity or visual parity.

Of 48 matched outfield detections on four hand-labelled frames, 45 showed
the expected kit, one was unknown, one showed another colour and one was
filtered. Previously 46 showed the expected kit. Both keeper samples had
distinct swatches. Check the opening pan, merged bodies near 22 s, the
filtered detection around 24.008 s and the touchline around 38–40 s.
People were detected in 1,630 frames. Ball and calibration were unavailable.

332 Python tests, 94 web tests, five release fixtures, Ruff, Pyright,
TypeScript, production build, Chrome and Playwright WebKit passed. Checked
five layout widths, wrapper fullscreen, window fallback, both Bundesliga
halves and the synthetic import flow. Full-speed browser playback sampled
1,460 distinct timestamps with no stale marks or disagreement with the
prepared display IDs and team codes. The recording is a browser capture.
The fictional demo and two 4 s and 7 s synthetic variants exercising
perspective, dim light, panning and occlusion use a separate detector.

**Next** — validate player identity during overlaps on four additional
permitted broadcasts. Recheck omitted players and compare alternative
trackers before any production claim. Physical phones, native Safari and
full-match footage remain unverified. No subsequent batch started.

## 6B.1 overlay refinement · previous checkpoint

Base `bb3586d` on `codex/v2.5-tactical-studio`. Keep the private reference
and all broadcast captures local. See [the standard and synthetic proof](docs/VISUAL-STANDARD.md).
Both leads must check the private benchmark before UI work. The web preview
expires after an hour. Upload the permitted clip again to reprocess it.

- Time-weighted display smoothing preserves raw observations. Brief merged
  boxes require matching boundaries. A dashed estimate needs supporting
  observations on both sides, never enters the map and cannot be selected.
- The local scoreboard reader recognized both team codes on the broadcast.
  The UI checks the selected fixture and both kit colours before labelling
  teams. Optional lineup colours were tested with mocked provider replies.
  Distinct shirts use diamonds. A colour alone cannot identify a keeper.
- Two specialists and an independent reviewer checked the changes. Fixed
  false text matches, alternate shirt handling, voting across contradictory
  evidence, overlapping guides and badges, and a keeper merge regression.
- Across 1,820 frames, the same 25,151 person boxes, scores, timings, cuts,
  gaps and missing ball and pitch observations were preserved. Mean centre
  deviation on 23,505 triples fell from 1.52 to 0.31 px. Changes in visible
  colour over 24,220 adjacent same-ID pairs fell from 518 to 299 including
  unknown transitions. Direct changes between known colours fell from 12
  to zero. These compare raw and display data on the same clip. IDs can
  still change or attach to the wrong person. Four labelled frames yielded
  46 correct outfield colours, one unknown and one other swatch among 48
  matched outfield detections. Two matched keepers had distinct colours.
- Browser recording sampled 1,419 distinct display timestamps at 1×. No
  stale markers or disagreement with the selected display samples. Median
  absolute media clock difference was 14 ms and p95 was 31 ms. This does
  not establish zero frame loss. Checked rendered samples throughout the
  clip and recorded problem windows. The synthetic demo plus two transformed
  clips exercised pan, lighting, partial occlusion and perspective.
- 329 Python and 81 web tests, Ruff, Pyright, TypeScript, production build
  and five release fixtures passed. Chrome and Playwright WebKit covered
  upload, playback, layout, fullscreen, cuts and seeks. A WebKit timeout
  after fullscreen exit at 00:05 did not recur in six focused repetitions
  or the subsequent full runs. Monitor it. Both Bundesliga halves passed.
  Native Safari, physical phones and live provider credentials remain untested.

**Open issues.** Single-frame spikes at 16.758 and 21.958 s and a short
merge at 22.225–22.350 s improved. Overlapping bodies and lost observations
still affect 22.092 and 24.625 s. Check the official near advertising
boards around 37.692–39.408 s for false team labels. Ball detection and
partial-view pitch calibration still failed on the broadcast. Do not claim
continuous tracking, full-match or URL support. The next proposed batch is
6B.2, pending approval. Use independently permitted clips with fresh labels.

## Batch 6B.1 follow-up · Fullscreen and kit colours

Local changes from `6aec117`. The browser used to expand only the video,
leaving its SVG sibling behind. `VideoPlayer.tsx` now expands the whole
player and keeps the same media element and clock. The fallback fills the
window and supports Escape. The reference recording informed the thin
boxes and compact markers. The colour and shape legend stays available in
fullscreen. A track number identifies a temporary detection. Shirt
numbers still require confirmation. The desktop and V2 paths are unchanged.

`api/detection.py` learns a pair of kit colours for the clip and filters
pitch pixels using a measured hue. Cuts and gaps clear individual evidence.
Weak patches require a matching current observation and two recent clear
readings on the same uninterrupted track. Unknowns remain visible in white.
A poor initial colour pair, occlusion, a similar shirt and pitch colour,
a goalkeeper or an official can still produce an incorrect result.

Two specialists handled kit grouping and browser regression tests. Independent
review identified green shirts filtered as grass, a mismatch at the limits
of the pitch hue range, loss of preview-only source time and missing shape
cues on labelled tracks. Fixed these and kept the legend on narrow screens.

**Validation on the same local excerpt.** All 1,820 timestamps, 25,151
person boxes, scores, cuts, gaps and missing ball and pitch observations
matched the previous analysis. Track associations can differ. The count of
adjacent readings switching between known and unknown on the same track
fell from 1,659/24,054 (6.90%) to 553/24,206 (2.28%). On the 23,935
identical links shared by both runs, switches fell from 1,637 to 516.
This measures label stability. It does not measure identity continuity.

Using the four manually labelled samples below, the same matching rule
found 48 outfield players and two keepers. Of those outfield detections,
45 matched the visually expected kit and three were unknown. One orange
keeper grouped with red, the other keeper stayed unknown. This small
in-sample check excludes missed detections and officials.

324 Python tests, 60 web tests, five release fixtures, Ruff, Pyright,
TypeScript, the production build and both Bundesliga halves passed.
Chrome and Playwright WebKit exercised the new recording at five sizes.
Both engines verified wrapper fullscreen at 1440 × 900, window fallback at
390 × 844, 844 × 390 and 320 × 640, plus seeks at cuts and the flagged gap.
The synthetic fullscreen regression passed in both engines. A full-speed
Chrome run sampled 1,454 distinct displayed timestamps. Rendered track IDs
and kit values agreed with the selected observations throughout. No markers
appeared without a sample. This checks rendering separately from detector
accuracy. Physical phones and native Safari remain untested.

## Batch 6B.1 · Seamless upload and first broadcast validation

Built locally from `ed3843f`. [Footage studio](README.md#footage-studio)
can import a large local recording directly. Select the matching fixture,
confirm identity and rights and choose **Upload and analyze**. Preview only
remains available. The server checks a bodyless request first and repeats the
checks on upload because the worker could become busy between requests.

- `api/fixtures.py` supplements provider and database matches with reviewed
  public fixture metadata. No raw data or event import. Additional matches
  need verification. Metrica remains test-only.
- The Next footage proxy streams to `api/footage.py`. The 1 GiB source
  limit is separate from the 128 MiB preview file limit. An isolated
  `api/video_worker.py` scales up to 4096 × 3072 source pixels within the
  side and area limits. It checks horizontal borders and retries with the
  full image when evidence changes. The original timestamps remain intact.
- `web/app/footage/` shows local selection, clip length, upload progress,
  cancellation, source dimensions, removed borders and analysis coverage.
  Automatic analysis reuses the local worker, cancellation and expiry.

**Private trial.** The owner confirmed local testing rights and match identity.
A 754 MiB MOV at 4096 × 2648 decoded to a silent 1280 × 722 preview.
The worker removed 210 rows above and 130 below the picture. All 1,820
presented timestamps were retained over 49.058 seconds. One interval was
flagged at 42.333 s. Three cuts were flagged, fewer than the visible edits.
The upload model found people in 1,630 frames, no ball observations, no
mapped player positions and no shirt suggestions. The mapper needs more
visible markings than the recording provided. Full tactical reconstruction
and identity continuity across these highlights remain unverified.

Four frames were manually labelled without overlays at source ticks 7215,
14405, 24010 and 26415 with time base 1/600. At a 16 px centre tolerance,
50 of 57 predicted people matched 63 labelled players including keepers and
excluding officials. That gives 87.7% precision and 79.4% recall on these
samples. Ball recall was 0 of 4 at a 6 px tolerance. Precision is undefined
with no ball predictions. These approximate labels cover a single edited
recording and do not establish population accuracy. See
`tests/score_broadcast.py` for the matching rule. Private labels, observations
and screenshots remain outside Git.

**Review and verification.** Two specialists handled the decoder and web UI.
Claude Code (Opus 5.5) reviewed the scoped source. Addressed retry resource
limits and progress, slow transfers, busy checks, keyboard focus and coverage
wording. The worker already rejects incomplete timestamp ledgers. A WebKit
intercept omits the request body, so the browser test checks headers and the
gateway test verifies the byte stream. V2 and structured tracking are unchanged.

317 Python tests, 60 web tests, Ruff, Pyright, TypeScript, production build,
five release fixtures and both Bundesliga halves passed. Chrome and Playwright
WebKit exercised the viewer at 1440, 1024, 768, 390 and 320 px. Chrome handled
the original upload. The final Mac check found an inherited Match centre tab
title. Route metadata now sets the Footage studio title and both engines
passed navigation and reload checks on the rebuilt application. Native Safari, physical phones, screen readers, hosted
CI and live provider lookup remain unverified. The combined Python suite logs
Mac library warnings. Runtime workers use separate processes.

## Batch 6B · Local computer vision prototype

Implemented locally from `9da3ca6`. Open [Footage studio](README.md#computer-vision-review),
run the synthetic demo and choose **Analyze footage**. See the two distinct
methods below. Uploaded video analysis requires the pinned local model.
No data migration, V2 CLI or structured tracking changes. No publication.

- `api/vision_worker.py` joins decoded preview frames to source timestamps.
  `api/detection.py` detects people and balls, groups kits by colour and
  associates temporary tracks. Predictions can help match detections but
  are never displayed as observations. A missing detection stays absent.
- `api/pitch_vision.py` estimates a new ground-plane homography per frame.
  Missing markings suppress the map. Only the video shows the ball because
  its height is unknown. The pitch is nominally 105 × 68 m.
- `api/footage.py` owns analysis cancellation, timeout and deletion.
  `web/app/footage/` synchronizes the overlay and pitch map with presentation
  time. A selection pauses playback. OCR is tentative. One confirmation
  per visible track segment is stored in the tab and lost on reload.

Two specialists implemented projection and browser review. Claude Code
(Opus 5.5) independently reviewed scoped source. Fixed similar-colour cut
handling, half-millisecond rounding, per-shot kit wording and cancellation
with a distinct timeout. The 6A encoder already checks zero-based timestamps.
Cuts remain heuristic. Similar viewpoints can still confuse identities.

**Local evidence.** On one fictional 60-second, 1,200-frame clip, match
detected foot points to generated labels one-to-one within 8 px and ball
centres within 5 px. The detector never receives those labels.

| Method on the same animation | Player precision / recall | Ball hits | Track switches | Changed ID after absence |
| --- | --- | --- | --- | --- |
| OpenCV demo segmentation | 99.91% / 99.91% | 1,200 of 1,200 | 1 | 1 of 9 |
| Upload model (YOLOX) | 99.06% / 83.76% | 0 of 1,200 | 189 | 120 of 959 |

The upload model produced zero ball detections, so its ball precision is
undefined on the animation. Both methods calibrated all 1,200 frames.
A separate synthetic camera check over 126 transforms measured 0.128 m
mean error on 728 visible held-out landmarks. These are synthetic results.
They establish no real broadcast accuracy. Nine rendered digit examples
passed the OCR test. The fictional shirts contain no authentic numbers.

Local checks passed with 305 Python tests including the optional local model,
51 web tests, Ruff, Pyright, TypeScript, production build and five release
fixtures. The combined Mac test process logs duplicate native library warnings.
Production decoding and analysis use separate processes. Chrome and Playwright
WebKit passed at 1440, 1024, 768, 390 and 320 px, including seek and overlay
checks. Both passed synthetic cancellation, retry and deletion. Existing
Bundesliga tests passed both halves, timing, restarts and jersey counts.
Screenshots are in ignored `reports/6b/`. No native Safari, physical phone,
screen reader, hosted CI or live API-Football validation in this batch.

**Next.** Obtain one authorized wide shot from a verified top-five league
match. Compare upload results with manual labels, especially small-ball
misses, partial views, pitch scale and shirt visibility. Do this before
assuming that inferred passes or movement totals are trustworthy. Batch 6C
and any GitHub push require separate approval.

## Batch 6A · Local broadcast footage processing

Implemented locally from baseline `15fb366`. [Footage studio](README.md#footage-studio)
accepts MP4 and MOV clips up to 256 MiB. It verifies the selected fixture,
requires confirmation of rights and match identity, and generates a silent
preview of up to 60 seconds. The built-in fictional match exercises the
decoder offline. The optional server-only API-Football lookup uses
`API_FOOTBALL_KEY`. No database migration. No player inference or tactical
export. No real video or private data belongs in Git.

The browser uses `web/app/footage/page.tsx` and a streaming Next.js proxy.
`api/fixtures.py` checks local or provider metadata. `api/footage.py` owns
temporary files, job lifetime and seeking. `api/video_worker.py` retains
source PTS and checks the output timeline. The read-only v1 API, V2 CLI
and tracking path remain separate.

Two implementation specialists handled UI and decoding. Claude Code
selected Opus 5.5 for one read-only review of the scoped source. It raised
five issues. Fixed preview slot exhaustion, non-square pixel scaling,
discarded preroll in edited files, the timeout on paused video streams
and repeated progress announcements. Added regression checks. The browser
keyboard check now parks the pointer outside the pitch to isolate hover.

Local verification passed with 288 Python tests, 43 web tests, five release
fixtures, Ruff, Pyright, TypeScript, production build and both Bundesliga
halves. Chrome and Playwright WebKit passed at 1440, 1024, 768, 390 and
320 px. The fictional clip decoded 1200 frames over 60 seconds. Both
browsers uploaded a generated file against an isolated test catalogue,
verified the final two seconds from a 58-second offset and deleted the job.
The normal catalogue was restored. Screenshots are in ignored `reports/6a/`.

No eligible licensed broadcast or API-Football key was available. Real
footage, live API access, physical phones, native screen readers and hosted
CI remain unverified. The optional lookup was tested with mocked responses.
Before relying on real footage, verify a permitted 60-second wide shot and
its source timing. See the 6B update above for the current status.

## Batch 5D.1 · Analytics refinement

Completed locally. SQLite migration 0003 adds a nullable lineup nickname.
Optional [pinned squads](data/SOURCE.md#optional-match-lineups) enrich the
Players, Squads and Passing views. The five Premier League fixtures now
show all 29 used substitutes' numbers and 49 nickname entries. One starter
has conflicting shirt numbers, so the app uses initials. DFL is unchanged.
Run `python -m database import-local` before restarting the API on another
checkout. The local preview accepts `/?match=<local-id>&view=passing`.

The network starts with fewer arrows on crowded pitches. Selection isolates
the player's passes, with dashed incoming lines, solid outgoing lines and
separate visible counts. The full player panel retains all connections.
The phone fixture strip follows selection. The missing favicon now resolves.

Independent review by GPT-6.2 Sol found that duplicate shirts could survive
event-only or conflicting multi-source imports. The importer now considers
all participating teammates' claims together. A regression test reproduced
the failure before the fix and passed afterward.

Verified locally with 265 Python tests, 39 web tests, five release fixtures,
Ruff, Pyright, TypeScript, a production build and the Bundesliga replay check.
Compared to the pre-migration backup, statistics matched on all eight fixtures.
Pass edges and coordinates matched for each half and the full match on all
five Premier League fixtures. Repeat import changed no rows. Chrome and
Playwright WebKit passed synthetic and real-fixture checks at 1440, 1024,
768, 390 and 320 px. Local screenshots stay in ignored `reports/5d1/`.

Safari loaded the catalogue and passing endpoint successfully. Native Safari
automation is disabled, so its full interaction suite remains unverified.
Physical devices, Firefox, screen readers and hosted CI remain unchecked.
No publication approved. Batch 6A requires separate approval.

## Batch 5D · Analytics dashboards and passing networks

Match Centre now has Overview, Stats, Players, Passing, Shots and Squads
tabs (plus Tactical view with tracking). One new endpoint,
`GET /api/v1/matches/{id}/passing`, feeds database rows through the team
reducer in `passing.py`; `/stats` gained `shot_assists`. Shots and the
timeline reuse `/events`. No schema change or new dependency. The
[plan and contract](docs/superpowers/plans/2026-12-27-batch-5d-analytics.md)
records the decisions.

Verified: 257 Python tests, 36 web tests, five release fixtures, Ruff,
Pyright, typecheck, production build, browser checks at 1440, 1024, 768,
390 and 320 px and the Bundesliga Studio browser check. On all five local
Premier League matches, edges and totals equal `passing.analyze_passes`.
Screenshots stay in ignored `reports/5d/`.

Independent review (Claude Opus) found no blocking defects and two
interpretation errors, both fixed: node labels guessed surnames from full
legal names, and set pieces pulled node positions to the touchlines.

At the end of 5D, StatsBomb nicknames and substitute shirt numbers were absent,
so nodes use numbers or initials. The data keeps the provider spelling
`N''Golo Kanté`. A full-match network is dense at low thresholds. Filtered
windows have no Python reference (checked by tests and one SQL spot
check). Own goals, staff cards and missing xG occur only in synthetic
tests. Safari, Firefox, physical touch devices and screen readers are
unverified, as is hosted CI. No publication approved. 6A not started.

## 5C follow-up · Jersey visibility and display motion

The web renderer used to hide shirt labels below a 3.2 m separation.
Badges now spread independently of source anchors. Turn Numbers off for
unlabelled dots. The display blends consecutive compatible observations
over at most 40 ms, including prefetched boundaries. Statistics and paused
frames use source samples. Do not infer missing motion during stoppages.

Independent review flagged severe corner congestion. Added a 22-player
corner regression and raised the layout iteration ceiling. Verified 244
Python and 22 web tests, type check, build and Chrome at three widths.
In the local penalty test H2 35:04 at quarter speed, all 22 shirts stayed
visible and both players and ball moved between measured samples. See
reports/5c/crowd.png locally for H2 34:06.64. No desktop renderer changes.

## Batch 5C · Interactive Web Tactical Studio

[Start both services](README.md#match-centre-on-the-web) and open
[Studio](http://127.0.0.1:3000/#studio). Select a player, step a sample or
jump to H1 15:00 for the corner. The opening event before tracking is
disabled. A recorded event and the actual restart can have different times.

The web clock fetches bounded windows, prefetches one successor and pauses
after a gap. The API includes verified roster metadata and desktop restart
markers. Verification caches the pinned digest decision per process using
file identity and change timestamps. This assumes stable local source files
and reliable filesystem metadata. Window movement estimates and restart
markers do not span window boundaries. Only supported events appear.

Independent review found timing drift at buffered boundaries, early gap
jumps, a first-period assumption and ambiguous event coverage. Fixed and
retested. 244 Python tests, five release fixtures, Ruff, Pyright, 16 web
tests, type check and production build passed. Local Chrome checks passed
at 1440, 390 and 320 px. Compared 3,259 frames in five Next.js responses
against the Python replay including H2 stoppage and the last window.
Safari, physical phones and hosted 5C CI remain unverified. Screenshots
stay in ignored reports/5c.
Batches 5B and 5C are local. No publication approved.

## Batch 5B · Local web match centre

[Launch instructions](README.md#match-centre-on-the-web). Run FastAPI on
port 8000 and Next.js on 3000. The browser uses a loopback-only read proxy.
Search, filters, scores, squads and coverage-aware stats use the local API.
Tracking fixtures offer a 15-second opening preview on 105 × 68 m pitches.
The desktop Studio remains the reference for full replay.

Independent review identified stale positions across gaps and unqualified
partial counts. Playback now jumps to the next available sample and pauses
with a gap notice. The stats view flags incomplete shot and pass outcomes
and xG. Browser checks exercise these cases using injected API responses.

Verified the production build, TypeScript, four gateway tests, Chrome at
1440, 390 and 320 px, 242 Python tests, five release fixtures, Ruff and
Pyright. All 375 frames of the opening Bundesliga response matched the
Python replay payload. Hosted web CI, Safari and physical phones remain
unverified. Batch 5A was published on the development branch at 896560b.
Batch 5B is local only. Video detection and export remain future work.

## Batch completion workflow

For every approved batch, run tests and request independent code review by
a different model. Resolve material findings, add regression tests and
recheck the fixes before local finalization. Record the result here, then
open the runnable feature or readable report on the development Mac and
verify launch. Follow the local master prompt for privacy and publication.
The [footage-to-video goal](ROADMAP.md#footage-to-tactical-video) is planned
for V3 and V4. V2.5 still uses structured tracking.

## Batch 5A — SQLite and FastAPI foundation

Run `python -m database import-demo` (or `import-local`), then `python -m api`
and open `http://127.0.0.1:8000/docs`. See the
[usage notes](README.md#local-database-and-api), the
[design decisions](PROJECT_PLAN.md#data-layer-decisions) and the
[task plan](docs/superpowers/plans/2026-12-23-batch-5a-sqlite-api.md).

- **Built:** `database/` (schema version 2, checksummed migrations, idempotent
  StatsBomb, DFL and synthetic imports, read queries) and `api/` (13 GET
  endpoints under `/api/v1`). Existing modules are unchanged.
- **Data:** five Premier League fixtures (events), Köln–Bayern (squads and
  tracking references) and the synthetic demos. No frames are stored.
- **Dependencies:** `requirements-api.txt` pins fastapi and uvicorn.
  `requirements-dev.txt` adds httpx2 (Starlette's test client), ruff and
  pyright. `ruff.toml` and `pyrightconfig.json` cover the new code only. All
  were installed in `.venv`. `playwright-cli` is a separate global tool.
- **Checks:** 242 tests (158 earlier), `verify_release.py`, ruff, pyright and
  a clean-clone rehearsal of the core and API jobs. A test compares team and
  player statistics from the API with the Python analysis on both demos and
  the five fixtures. Hosted CI has not run.
- **Performance (development Mac):** local import 0.5 s for a 4 MB database.
  Catalogue and statistics requests 1–7 ms. Köln–Bayern tracking about 0.3 s
  for 10 s and 0.4 s (3.4 MB before compression) for 60 s.
- **Independent review:** Opus reviewed `1c3140c..09ceb59`. Nothing critical
  or important. All four minor findings are fixed with regression tests: pass
  accuracy under partial coverage, `{}` for unknown events, two missing
  lookup indexes and code errors reported as "unavailable".

Limitations:

- DFL match events are not imported (`not_imported`, statistics null). Events
  for a requested clip come with the tracking response.
- Tracking re-hashes the 420 MB position file on every request. Cache the
  verification before 5C streams windows continuously.
- StatsBomb lineups hold starters and used substitutes, not the unused bench.
- A provider renaming a team is rejected as an identity conflict. Player
  names follow the latest import. No cross-match aggregates yet.
- Name search ignores case for ASCII only. `/docs` needs the Swagger CDN.
- No CORS. Batch 5B uses a same-origin Next.js proxy.
- Restart markers are still derived only in Studio. Windows and Linux are
  unverified.

## Batch 4G — shared workflow and browser preparation

Codex reads AGENTS.md and Claude Code imports it via CLAUDE.md. Use one
integration lead and save branch-specific Handshake notes at milestones.
A switch is manual. Inspect dirty files and stop the previous lead first.

Run `python web_preview.py` and open `reports/web/index.html`. This offline
proof renders 375 synthetic samples with the Studio palette. The desktop
renderer and tracking pipeline remain unchanged. There is no web server
dependency or real match input. The next proposed web step is a read-only
API backed by repeatable SQLite imports, pending scope approval.

Independent review found no blocker. Unknown teams now have a neutral
colour and unknown play status has a gold ball. Checked 158 tests, five
local fixtures with plots, Chrome playback, pause, seek and replay, and
desktop and phone layouts. Rechecked the five web tests and the standalone
HTML after the colour change. Safari and live cross-provider takeover
remain untested. No public deployment or hosted CI run.

## Batch 4F follow-up — realistic ball motion and restarts

Approved choices: blend real samples, mark restart spots, show height.

- **Live motion:** Studio blends players and the ball between consecutive
  real 40 ms samples while playing (previously synthetic only). Over the
  first 60 s at 120 Hz, the ball stays still on only 12 of 7,195 display
  frames, where it was held for several refreshes per sample before. The
  ball never blends when either sample is dead, so restart jumps stay jumps.
  The badge reads "Bundesliga / Interpolation on" while playing.
- **Height:** loader keeps DFL Z as `BallObservation.height`. Above 0.3 m the
  ball lifts off a ground shadow (lift capped at 3 m). Throw-ins show the ball
  at about 2 m in the thrower's hands.
- **Restarts (`studio/restarts.py`):** during a stoppage, a dashed ring marks
  the recorded spot from the first live sample. A type and taker shirt appear
  only when a DFL restart event's player is recorded within 3 m of the spot,
  from 2 s before to 8 s after the live sample. The source can mark the ball
  live before the logged throw. Otherwise it reads "Restart". Full match: all
  52 ThrowIn events, 10 corners, 13 goal kicks, 19 free kicks, 2 kickoffs and
  1 penalty matched. 4 remain "Restart".
- **Not done:** no estimated path from the held spot to the restart spot.
  Stoppages split across a clip edge show no marker.
- **Independent review:** Sonnet 5.5 reviewed 2eca590..cb2dc74, and Fable 5.2
  reviewed 8cd3808 (Sonnet wrote that commit). No critical findings. Fixed:
  - Restart type and taker now need the event's player at the spot. Before,
    any nearby event or the nearest player of either team could set them.
  - The restart cache compares objects, not recycled `id()`.
  - A dead ball is not lifted.
  - Z parse errors raise `TrackingError`.
  - Validation rejects a non-boolean `alive`.
  - Fan mode keeps "All players tracked" during stoppages.
  - Status-text, window-boundary and marker-position tests were added.
- 153 tests pass. Check:
  `.venv/bin/python -m studio --match koln-bayern --half 1 --start 0 --seconds 30 --frame 380`
  (throw-in stoppage), then press Space.

## Batch 4F complete locally — tracking integrity audit

Programmatic audit of both halves (all 145,967 Köln–Bayern samples). Raw XML
and loader output match exactly (690,000 sampled values, no mismatches). No
missing ball or player samples, no player teleports, no timing gaps.

- **Ball "freezes":** source limitation plus a defect. The DFL ball has a
  `BallStatus` flag. All 103 dead-ball periods (41 + 62) hold one position for
  the whole stoppage, then the source jumps to the restart spot (60 of 101
  jumps exceed 5 m, up to 53 m after a goal). The loader discarded the flag,
  so holds and jumps looked like bugs. Not fabricated data: positions unchanged.
- **Ball "disappears":** not reproduced. The ball is up to 2.8 m outside the
  pitch while out of play, inside the 4 m surround, so it still draws.
- **Player clusters:** legitimate. 324 of 337 sustained (≥1 s) same-team
  clusters under 1 m, and all 57 frozen-position runs (≥2 s), lie inside
  dead-ball periods (huddles, walls, celebrations, set pieces).
- **Fix:** `BallObservation.alive` carries the source flag (None when absent,
  error on unknown values). Both modes draw a dead ball as a hollow ring and
  say "Ball dead (held)" (Tactical) or "Ball out of play" (Fan).
- **Limits:** the source has no ball positions during stoppages, so restart
  jumps remain. Event type labels for corners/free kicks were not used to
  re-time them. Audit scripts were temporary and are not committed.
- 145 tests pass (3 new). Opened Studio at the first dead ball:
  `.venv/bin/python -m studio --match koln-bayern --half 1 --start 0 --seconds 30`.

## Batch 4E complete locally — synchronized Bundesliga events

Open the [event list](README.md#synchronized-bundesliga-events) with the
three pinned J03WMX files installed under ignored `data/raw/tracking/`.

```sh
.venv/bin/python -m studio --match koln-bayern --half 2 --start 2040 --seconds 300 --events
```

Press E or use Events. Click a row or diamond to pause at the source sample
at or before the DFL log time. Numbered groups open the list. The default
demo and Studio without event XML retain the original controls. Read
[alignment and limits](data/TRACKING.md#koln-bayern-event-feed) before
expanding coverage. The event adapter has no graphics dependency. The
position adapter, playback clock, trails and V2 contracts are unchanged.

Checked 21 windows across both halves. Of 388 supported entries, 387 had
a frame within 40 ms at or before the logged time. The first kickoff predates
tracking and has no seek target. Checked all ten observed substitution
boundaries. The UI shows log offsets only when the change is visible in the
clip. The gap between the log and the physical action remains uncertain.

Independent model review approved the final changes after the signed kickoff
time and frame-selection wording were clarified. A separate UI review used
only synthetic mockups. Nearby markers now group, and compact text and
substitution offsets are easier to read. Checked compact, desktop and 2×
rendering locally. All 142 tests passed with the optional local files and
the five-fixture release check passed with plots. In a portable copy, 95
core tests passed with 47 skips and 136 graphics tests passed with six
local skips. Hosted CI awaits an approved push.

## Batch 4D complete locally — football events and CI

Run the [fictional event demo](README.md#football-events-v25-development)
with `.venv/bin/python match_analysis.py --data-dir examples/events-demo --match-id 2 --events-json events-demo.json`.
Use a new filename. Read [event coverage and counting rules](data/EVENTS.md).
The report uses the existing loader snapshot and has an independent version.
V2 defaults and schemas, the Liquid Glass UI and tracking playback are unchanged.

Independent review approved the corrections to shootout exclusion, incomplete
halves, linked sanctions and offside attribution. Direct kickoff shots and
interception passes now have explicit coverage. The latter are separate
from standalone interception attempts.

Verified 131 local tests and `.venv/bin/python verify_release.py --plots` on
five checksum-pinned Premier League matches. The verifier compares per-event
credits and team and player totals with numeric source codes. In a copy without
raw files, 90 core tests passed with 41 skips and 127 graphics tests passed
with four local checks skipped. The [workflow](.github/workflows/tests.yml)
test commands passed locally on macOS. Hosted Ubuntu execution awaits an approved
push. Keep both Git identities on the verified GitHub no-reply address.

## Batch 4C complete — Bundesliga replay

Run `.venv/bin/python -m studio --match koln-bayern` from the project root.
The [DFL/IDSSE setup](data/TRACKING.md#koln-bayern-setup) is already installed
locally. Keep XML and real-match screenshots out of Git. The public default
remains the fictional demo. Metrica stays test-only.

Try `--half 2 --start 990 --seconds 30` with the match command to inspect
the #25 to #22 change. Selection stays with the original person. A replacement
starts a separate trail. Studio displays half-relative time and DFL frame IDs.
The adapter reads bounded clips of up to five minutes from the pinned release.
Only synthetic playback interpolates. Player cards use provider names, numbers
and role codes. No player photos or inferred live roles.

Verified all 145,967 frames in bounded windows and checked macOS Retina
selection, play, pause, Fan mode and off-screen layouts. See
`tests/test_idsse.py` for portable and optional local checks.

## Batch 4B complete — desktop redesign

The [design brief](docs/CLAUDE-UI-BRIEF.md) has been implemented and reviewed.
Run `.venv/bin/python -m studio --frame 180`. Press M for Fan or Tactical,
H for Playback Controls, and Space to play. Check the [player card](examples/tracking/studio.png),
[compact layout](examples/tracking/studio-compact.png) and [guide](examples/tracking/playback-controls.png).

The Studio uses pygame-ce's high-DPI window, cached tinted panels and system
fonts. Layout converts mouse points to device pixels. Tracking records and
the playback engine remain unchanged. Read the [display interpolation rules](data/TRACKING.md#playback-timing)
before adapting the renderer to a new source. Only synthetic samples are
eligible for smoothing. Batch 4C adds verified profiles for one fixture.

Verified on macOS with native Retina playback and compact resizing. Run
`.venv/bin/python -m unittest discover -s tests` for regressions. Windows
and Linux remain unverified.

## Batch 4A — player interaction

Run `.venv/bin/python -m studio --frame 180`. Click N05 to inspect its
track, team and coordinates. Press T for the four-second trail and H for the
[Playback Controls](README.md#playback-controls). Check H07 at frames
199–215 and the ball at 304. The trail logic in tracking/trails.py uses
contiguous time-bounded samples. Selection survives missing positions.
Layout in studio/controls.py supplies the same projection to hit testing
and rendering. The guide pauses replay and restores the prior state.

## Batch 3 complete — animated playback and controls

Run `python -m studio` and press Space. See the [control table](README.md#tactical-studio-preview-v25-development)
and [timing conventions](data/TRACKING.md#playback-timing). The clock lives
in tracking/playback.py. Input and hitboxes live in studio/controls.py.
Use `python -m unittest discover -s tests -p test_playback.py` for clock tests.

## Batch 2 — pitch renderer

See the [Studio setup](README.md#tactical-studio-preview-v25-development).
Run `python -m studio` with pygame-ce installed. Use `--frame 200` or
`--frame 304` to inspect missing observations. The renderer accepts only
two-team synthetic sequences. L toggles track IDs and Esc exits.

The cached field and markers share a uniform projection in studio/pitch.py.
Resize the native window and inspect both compact and full layouts. Run the
Studio checks with `python -m unittest discover -s tests -p test_studio.py`.

## Batch 1 complete — tracking foundation

The [V2 release](https://github.com/kbhreddy/matchlens/releases/tag/v2.0.0)
remains the event analytics baseline. Its CLI, exports and optional reports
are unchanged. The separate tracking package now loads immutable sequences
from synthetic JSON and paired Metrica CSVs without third-party dependencies.

See [tracking conventions and checks](data/TRACKING.md) for the data contract,
source attribution, optional local files and clip examples.

```sh
python -c "from tracking import load_synthetic; s = load_synthetic('examples/tracking/demo.json'); print(s.source, len(s.frames))"
python -m unittest discover -s tests
python match_analysis.py --data-dir examples/demo --match-id 1
```

The [V2 release checks](RELEASE.md) use five additional local event fixtures.

## Permanent scope and demo priority

Apply the [Big Five selection rules](PROJECT_PLAN.md#permanent-competition-scope)
to every future batch. Use synthetic data for the initial renderer. Metrica
is test-only, including local use. For the first real demo, prioritize
[Bundesliga tracking](data/TRACKING.md#bundesliga-demo-priority) from Köln
versus Bayern. Verify the DFL metadata and position file belong to the same
match before rendering. The pinned adapter is in tracking/idsse.py.

## Next milestone

Batch 6B.2 is proposed for small-ball tracking, calibration on partial pitch views
and player association. Test against fresh, permitted continuous footage before
connecting to synchronized Tactical Studio. Further batches and publication
require separate approval. See the
[web-first plan](ROADMAP.md#v25-status-and-web-first-plan), which also lists
the V2.5 readiness checks that are still open.
