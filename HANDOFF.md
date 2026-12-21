# MatchLens V2.5 development handoff

Start from the [V2.0.0 release](https://github.com/kbhreddy/matchlens/releases/tag/v2.0.0). The engine consumes local event files. The next experiment is an independent desktop replay prototype using Pygame. Tracking and video are outside V2.

Review the [architecture](PROJECT_PLAN.md), [roadmap](ROADMAP.md) and [release checks](RELEASE.md). Run the synthetic tests and demo before modifying the engine.

```sh
python -m unittest discover -s tests
python match_analysis.py --data-dir examples/demo --match-id 1
```

## First design decision

Design a small tracking sequence with timestamps, coordinate units, orientation, stable track IDs, team IDs, ball observations and explicit gaps. Agree on a permitted sample and synthetic tests before adding Pygame. The first demonstration should render a short sequence, pause, seek and step without changing the underlying data. Test that seeking to the same frame gives the same positions.

Keep tracking records distinct from event records. V2 provides isolated event locations, not continuous trajectories. Keep football calculations in the Python core. Defer computer vision to V3.
