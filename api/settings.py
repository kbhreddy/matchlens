"""Where the API reads its database and source files."""

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    db_path: Path
    data_dir: Path
    project_root: Path

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            db_path=Path(os.environ.get("MATCHLENS_DB")
                         or PROJECT_ROOT / "data" / "local" / "matchlens.db"),
            data_dir=Path(os.environ.get("MATCHLENS_DATA_DIR") or PROJECT_ROOT / "data" / "raw"),
            project_root=PROJECT_ROOT,
        )
