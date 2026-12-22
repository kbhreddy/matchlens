"""Launch the optional desktop viewer with the bundled fictional sequence."""

import argparse
import os
from pathlib import Path

from tracking import load_synthetic, TrackingError

DEMO = Path(__file__).resolve().parents[1] / "examples/tracking/demo.json"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m studio", description="MatchLens Tactical Studio | Synthetic demo")
    parser.add_argument("--frame", type=int, default=0, help="initial paused frame index (default 0)")
    args = parser.parse_args(argv)
    try:
        sequence = load_synthetic(DEMO)
    except TrackingError as exc:
        parser.error(str(exc))
    if not 0 <= args.frame < len(sequence.frames):
        parser.error(f"frame must be between 0 and {len(sequence.frames) - 1}")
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
    run(sequence, args.frame)


if __name__ == "__main__":
    main()
