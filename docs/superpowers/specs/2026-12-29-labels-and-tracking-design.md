# 6B.8 · A label on every player, and steadier tracking

**Why.** A viewer should be able to tell each player apart, on any uploaded clip.

**Goals**
- Every drawn box has a label: team, REF, GK, or `?` when the shirt is unsure.
  Crowded labels stack. They no longer fade out. Phone widths included.
- A hard camera cut is found whichever person detector is used.
- Remove the repeated RF-DETR box if a safe, general rule exists.
- RF-DETR people become the default on the development Mac only, when its local
  environment and weights exist. Everyone else and CI keep YOLOX.
- A short trial: are shirt numbers legible in the full-resolution recording?
- Proofread user-facing text.

**Not in scope.** Player names, lineup entry, automatic numbers, guessed teams.

**Approaches considered.** Labels and tracking first (chosen). Manual naming from
pasted lineups: many repeat clicks while tracks still break. Automatic names:
needs number reading and far steadier tracking, highest risk of wrong names.
