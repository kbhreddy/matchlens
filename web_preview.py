"""Build an offline browser proof from the bundled synthetic fixture only."""

import json
from pathlib import Path

from tracking import load_synthetic
from web_replay import replay_payload

ROOT = Path(__file__).resolve().parent


def preview_html() -> str:
    clip = load_synthetic(ROOT / "examples/tracking/demo.json")
    payload = json.dumps(replay_payload(clip), allow_nan=False, separators=(",", ":"))
    template = (ROOT / "web/preview.html").read_text(encoding="utf-8")
    return template.replace("__REPLAY__", payload.replace("<", r"\u003c"))


if __name__ == "__main__":
    target = ROOT / "reports/web/index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(preview_html(), encoding="utf-8")
    print(target.relative_to(ROOT))
