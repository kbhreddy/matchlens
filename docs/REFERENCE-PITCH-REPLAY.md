# Reference: pitch-replay

<https://github.com/Sujar-Henry/pitch-replay> (MIT), read at commit `ad04c01`.
Saved to speed up MatchLens development.

## Owner's rule

Treat it as an answer sheet, not something to copy. Use it as a guide, then
solve each problem MatchLens's own way. Only our own version of an idea goes
in. Do not paste its code, text or images. If that ever changes, ask the owner
first and keep its MIT notice.

## Ideas worth studying

From its `docs/extract.md`. Its code has not been read or run.

| Their idea | MatchLens question to answer our way |
| --- | --- |
| The user clicks pitch landmarks on a few frames | What is the fewest clicks that works in the web player, on a phone too? |
| Optical flow carries the mapping between frames | Can `api/camera_motion.py` already do this? |
| Estimated mapping error, with untrusted frames left empty | How do we show "unknown" without inventing positions? |
| Nothing carries across camera cuts | `hard_cut` already marks them. |
| Footage and pitch side by side | How does this join the Tactical Studio? |

Keep MatchLens's own rules: no invented positions, names or numbers.
