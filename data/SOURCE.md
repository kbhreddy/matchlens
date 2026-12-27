# Data source

**Provider:** StatsBomb Open Data (Hudl StatsBomb)
**Repository:** https://github.com/hudl/open-data (old `statsbomb/open-data` links redirect here)
**Terms:** "StatsBomb Data: User Agreement Standard Terms", last updated 8 September 2023 —
https://github.com/hudl/open-data/blob/master/LICENSE.pdf

Raw files are stored only in `data/raw/`, which is git-ignored. Do not commit, upload, or share them.

## Files in use

| Local path | Source URL (pinned to revision) |
| --- | --- |
| `data/raw/matches/2/27.json` | https://raw.githubusercontent.com/hudl/open-data/4b73468fc5b0f1950f9f66fada70ad3a4f9327cb/data/matches/2/27.json |
| `data/raw/events/3754013.json` | https://raw.githubusercontent.com/hudl/open-data/4b73468fc5b0f1950f9f66fada70ad3a4f9327cb/data/events/3754013.json |

- **Source revision:** commit `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`
- **Retrieved:** 2026-11-04 22:58 UTC
- **SHA-256** (to confirm a re-download is identical):
  - `matches/2/27.json`: `e07d6d360b30e0cd17f9aeea0db1502d2a5666d298f1b44b83a2d2f21ba3d21b`
  - `events/3754013.json`: `e148a96760e1318228fc42402a3338deeba8cec152e00a7384da7f1e09c448aa`

## Optional five-match verification

The [checksum manifest](checksums.sha256) covers the two default files and four additional event files from the same revision. Paths are relative to data/raw. Run the README download commands first to set the base URL, then download the extra games into an empty destination for each file.

```sh
for id in 3754045 3754085 3754174 3754229; do
  curl -fL "$base/events/$id.json" -o "data/raw/events/$id.json" || break
done
python verify_release.py
```

```powershell
foreach ($id in 3754045,3754085,3754174,3754229) {
  Invoke-WebRequest -Uri "$sourceBase/events/$id.json" -OutFile "data/raw/events/$id.json"
}
python verify_release.py
```

The verifier checks every file against its recorded SHA-256 digest before analysis. It never downloads data. The original retrieval date above refers to the two default files only.

## Optional match lineups

For the local web app, use the same pinned revision as the events. Run
the README download steps first to set the base URL. Skip files you
already have. The V2 release verifier does not require these files.

```sh
mkdir -p data/raw/lineups
for id in 3754013 3754045 3754085 3754174 3754229; do
  file="data/raw/lineups/$id.json"
  test -f "$file" || curl -fsSL "$base/lineups/$id.json" -o "$file" || break
done
```

```powershell
New-Item -ItemType Directory -Force -Path data/raw/lineups | Out-Null
foreach ($id in 3754013,3754045,3754085,3754174,3754229) {
  $file = "data/raw/lineups/$id.json"
  if (!(Test-Path $file)) {
    Invoke-WebRequest -Uri "$sourceBase/lineups/$id.json" -OutFile $file
  }
}
```

Run `python -m database import-local` to refresh matches with local events.
The event feed determines participation. Unused substitutes stay excluded.
In match 3754229 the event and squad sources disagree on one starter's
number. MatchLens keeps the name and shows the number as unknown.

## Selected match

| Field | Value |
| --- | --- |
| Competition | Premier League (ID 2), verified in `data/competitions.json` at the same revision |
| Season | 2015/2016 (ID 27) |
| Match | Leicester City vs Chelsea (ID 3754013), 2015-12-14 |

## Re-downloading

From the project root (Git Bash):

```sh
REV=4b73468fc5b0f1950f9f66fada70ad3a4f9327cb
B=https://raw.githubusercontent.com/hudl/open-data/$REV/data
mkdir -p data/raw/matches/2 data/raw/events
curl -fsSL "$B/matches/2/27.json" -o data/raw/matches/2/27.json
curl -fsSL "$B/events/3754013.json" -o data/raw/events/3754013.json
```

## Attribution and use requirements (from the terms)

- Any published analysis must credit StatsBomb with the StatsBomb logo (§1.4, p.2). Get the logo from the official media pack.
- Analysis and conclusions may be shared publicly (intro, p.1).
- The data itself may not be distributed, reproduced, or provided to third parties (§1.2.1, p.1; §7, p.4).
- No commercial use of the data or derived analysis (§1.2.2, p.1).
- StatsBomb asks users to register at statsbomb.com/resource-centre (intro, p.1; §2.2, p.2).

Resolve permitted publication and third-party use before sharing outputs.

## Known data quirks

- Player name stored as `N''Golo Kanté` (doubled apostrophe) in the source events file.
- The match `kick_off` time has an undocumented timezone; display the date only.
