# MatchLens V2 · v2.0.0

## Reproduce the checks

Start in the source root using a fresh Python 3.13 environment. Follow [setup](README.md#run-locally). Synthetic tests require no downloads. The separate integration check uses the [five pinned local fixtures](data/SOURCE.md#optional-five-match-verification). Supply --data-dir PATH to use an existing raw directory elsewhere.

```sh
python -m unittest discover -s tests -v
python verify_release.py
python -m pip install -r requirements-plots.txt
python -m unittest discover -s tests -v
python verify_release.py --plots
```

The standard-library run should pass 49 tests and skip four rendering tests. The plotting environment should pass all 53. The integration script writes to a temporary directory and removes the outputs on exit. The full run renders a shot report and a passing report for every fixture.

## Acceptance checks

- Verify input checksums, source event IDs, per-team xG, passing completions and directed network weights.
- Parse match and batch JSON after writing. Compare each nested match with its independent export.
- Repeat and reverse the selection, group home and away appearances, and verify a deliberately missing fixture gives partial status without losing valid results.
- Preserve single-match CLI defaults. Additional local downloads expand automatic batch discovery.
- Inspect the distribution for credentials, local paths, real event records and generated reports.

## Scope and limits

The local reference environment is macOS with Python 3.13.17. Windows and Linux commands are provided but have not been exercised there. The sample covers five Premier League matches from one season. Extra time, shootouts, missing values and cross-season identity use synthetic fixtures. Match and batch JSON have formal schemas. Timeline and passing JSON have example contracts and behavioral tests.

The archive contains source, tests, documentation, schemas, checksums and synthetic examples. It excludes the virtual environment, real input data and real reports. See the [provider terms](data/SOURCE.md) before sharing any reports based on real data.
