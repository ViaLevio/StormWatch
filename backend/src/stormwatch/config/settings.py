import os
from dataclasses import dataclass, field
from pathlib import Path


def fixture_directory() -> Path:
    configured = os.environ.get("STORMWATCH_FIXTURE_DIR")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[4] / "contracts" / "examples"


@dataclass(frozen=True)
class Settings:
    fixture_dir: Path = field(default_factory=fixture_directory)
