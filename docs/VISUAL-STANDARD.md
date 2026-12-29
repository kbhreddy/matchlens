# MatchLens visual and playback standard

The private benchmark lives on the development Mac. Follow the direct
inspection step in [AGENTS.md](../AGENTS.md) before any UI work or testing.
Keep the Liquid Glass styling and prioritize legible football action.

## Compare the same behaviours

Use elapsed recording time. The broadcast clock is a different clock.

| Reference interval | What to inspect in MatchLens |
| --- | --- |
| 00:00–00:05 | Scoreboard clearance, readable colour chips and thin boxes. Check first frame and first play. |
| 00:05–00:09 | Follow several players through the midfield pan. Compare feet, heads, edges and direction changes at 1× and slow speed. |
| 00:12–00:14 | Check the distinct yellow goalkeeper. Separate officials, keepers and uncertain shirt readings from outfield team assignments. |
| 00:17–00:25 | Check overlapping bodies, label collisions, partial occlusion, camera motion and off-screen exits. |
| 00:25–end | Compare pitch map, selected player and event feedback with the source when supported. Check final frame, seeks and replay. |

Read both team abbreviations when available. Search verified fixture and lineup
colours, then check against the jerseys actually worn. Away and alternate kits
can differ from club branding. Require independent support for both assignments.
Preserve a stable kit palette across edits while resetting individual evidence.
Do not turn a colour guess into a name, number, team or role. Never cover a
measurement gap with an unmarked prediction.

## Before calling a batch complete

1. Experience the entire flow as a first-time user. Upload, select the match,
   check permission, cancel and retry, follow processing, seek, select a player,
   toggle overlays, expand and exit fullscreen, and use available tactical
   controls. Check desktop, phone, touch and keyboard layouts.
2. Run focused tests, full suites and independent review. Vary angle, duration,
   lighting, camera movement, strip similarity, cuts and occlusions. Separate
   synthetic trials from unseen permitted broadcasts. Record missing coverage.
3. Watch the output throughout. Log clip-relative timestamps for jumps, delayed
   boxes, dropped frames, switches, collisions and stuck overlays. Compare
   source ticks, displayed frames and raw detections. A low jitter metric alone
   cannot establish accuracy. Diagnose the cause and change method if a fix
   fails. Recheck affected windows and the full clip.
4. Update the handoff, changelog and GitHub development branch.
   Review the complete outgoing history and author identities. Use only
   synthetic screenshots or motion examples cleared for public use. Keep the
   recording, source footage, private captures, diagnoses and local URLs out
   of Git. Send the owner a concise report with evidence, playable clips,
   screenshots, preview link, known issues and verification results.

## Scaling boundary

Keep decoder timestamps, observations, presentation filters and review evidence
separate. Longer uploads will need bounded chunks with overlapping temporal
context, camera-cut resets and one timeline. Revalidate seams, processing
recovery and memory limits before claiming 90-minute support. URL ingestion
needs a supported, authorized source with the same rights and league checks.

## 6B.6 footage checks

Review the full clip at normal speed on a desktop and inspect the same
moments at phone width. Compare the silent preview with the source at
equal size and sample times. Check cyan and pink outlines on opposing
kits, amber on supported goalkeepers and slate on officials and unknowns.
Outlines stay one screen pixel wide, two when selected. The thin gold ring
must surround the measured ball and disappear at the first missing sample.
Check both sides of a sustained shirt change. A new track starts at the
first supported opposing reading. Record missed detections separately from
short appearances hidden by filtering.

## 6B.2 player tracking

Thin player outlines and small badges leave more of the match visible.
Choose **Show raw detections** under the player to compare a paused frame.
It bypasses display smoothing and the minimum duration filter.
In either view, the player selector, review and coverage use observations.
The screenshot shows fictional teams at 00:05. See the [phone layout](proof/6b2-phone.png).

![Liquid Glass footage player with fine outlines, tactical map and raw inspection control](proof/6b2-overlay.png)

The video draws measured boxes only. Check that a missing observation
leaves no outline, including at cuts and timing discontinuities. Inspect
full-speed motion alongside raw detections. Filtering reduces flashing at the cost
of hiding some real observations. Track both outcomes in the handoff.

## 6B.1 overlay refinement

The footage player now stabilizes measured boxes for display, fades team
badges around nearby players and keeps the overlay visible in fullscreen.
The scoreboard reader checks pairs of three-letter codes on coloured tiles
against the selected fixture. Team labels also require shirt colour evidence.

These examples show the fictional demo at 00:05. Its full-pitch view
supports the map and ball. A real broadcast can have much less coverage.
[View the phone layout](proof/6b1-phone.png).

![Desktop demo with two kit groups, yellow keepers, playback and the pitch map](proof/6b1-overlay.png)

### What was verified

- One authorized 49-second broadcast, a 60-second fictional clip and two
  transformed synthetic clips of four and seven seconds. The variants
  exercised brightness changes, perspective, panning and partial occlusion.
  The synthetic detector differs from the real one.
- On 23,505 triples of adjacent same-track observations in the broadcast,
  mean box-centre deviation from a time-weighted line between neighbours
  fell from 1.52 px to 0.31 px. A real change of direction can also raise
  this metric. Use manual labels to evaluate correctness.
- Four annotated frames contained 63 labelled people. Of the 50 matched
  detections, 46 of 48 outfield matches showed the expected shirt colour.
  Both matched keepers had distinct swatches. Thirteen labels had no
  matching detection. This small sample is from the development clip.
- Camera cuts, missing players, merged bodies and the lack of ball and
  pitch calibration on that clip remain limits. Validate against more
  independent broadcasts before claiming continuous tracking.
