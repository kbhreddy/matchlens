"""Run the API on this machine only: python -m api [--port N]"""

import argparse
import os

import uvicorn

from api.app import create_app
from api.player_detector import local_defaults
from api.settings import PROJECT_ROOT, Settings


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m api",
                                     description="Serve the local MatchLens API.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    local_defaults(PROJECT_ROOT / "data/local/detector.env", os.environ)
    uvicorn.run(create_app(Settings.from_env()), host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
