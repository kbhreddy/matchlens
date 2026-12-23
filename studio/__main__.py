"""Launch the optional desktop viewer for a synthetic or Bundesliga clip."""

import argparse
import os
from pathlib import Path
import sys

from tracking import load_koln_bayern, load_synthetic, TrackingError

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/tracking/demo.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m studio", description="MatchLens Tactical Studio")
    parser.add_argument("--frame", type=int, default=0, help="initial paused frame index (default 0)")
    parser.add_argument("--match", choices=["koln-bayern"], help="open the local Bundesliga fixture")
    parser.add_argument("--half", type=int, choices=[1, 2], help="match half (default 1)")
    parser.add_argument("--start", type=int, help="seconds from the first sample of the half")
    parser.add_argument("--seconds", type=int, help="clip length in seconds (1–300, default 60)")
    parser.add_argument("--events", action="store_true", help="open the verified Bundesliga event list")
    args = parser.parse_args(argv)
    options = {key: value for key, value in vars(args).items()
               if key in ("half", "start", "seconds") and value is not None}
    if (options or args.events) and not args.match:
        parser.error("--half, --start, --seconds and --events require --match koln-bayern")
    directory = ROOT / "data/raw/tracking/J03WMX"
    try:
        sequence = (load_koln_bayern(directory, **options)
                    if args.match else load_synthetic(DEMO))
    except TrackingError as exc:
        parser.error(str(exc))
    if not 0 <= args.frame < len(sequence.frames):
        parser.error(f"frame must be between 0 and {len(sequence.frames) - 1}")
    events = None
    if args.match and (args.events or (directory / "events.xml").exists()):
        from tracking.idsse_events import load_clip_events
        try:
            events = load_clip_events(directory, sequence)
        except TrackingError as exc:
            if args.events:
                parser.error(str(exc))
            print(f"Events disabled: {exc}", file=sys.stderr)
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    try:
        import pygame
    except ModuleNotFoundError as exc:
        if exc.name != "pygame":
            raise
        parser.error("Install requirements-studio.txt in your environment (see README.md)")
    if not getattr(pygame, "IS_CE", False):
        parser.error("Studio requires pygame-ce. Use a separate environment from standard pygame.")
    from .app import run
    run(sequence, args.frame, events=events, show_events=args.events)


if __name__ == "__main__":
    main()
