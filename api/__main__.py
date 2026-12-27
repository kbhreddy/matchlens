"""Run the API on this machine only: python -m api [--port N]"""

import argparse

import uvicorn

from api.app import create_app
from api.settings import Settings


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m api",
                                     description="Serve the local MatchLens API.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    uvicorn.run(create_app(Settings.from_env()), host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
