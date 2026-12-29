"""Load the list of targets to watch from a YAML file."""

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import yaml


@dataclass(frozen=True)
class Target:
    name: str
    url: str
    interval: float = 30.0
    timeout: float = 5.0
    expect_status: int = 200


def load_targets(path: str | Path) -> list[Target]:
    raw = yaml.safe_load(Path(path).read_text()) or {}
    targets = [Target(**item) for item in raw.get("targets", [])]
    if not targets:
        raise ValueError(f"{path} has no targets")
    names = [t.name for t in targets]
    if len(set(names)) != len(names):
        raise ValueError("target names must be unique")
    for t in targets:
        if urlparse(t.url).scheme not in {"http", "https"}:
            raise ValueError(f"{t.name}: url must start with http:// or https://")
        if t.interval <= 0 or t.timeout <= 0:
            raise ValueError(f"{t.name}: interval and timeout must be positive")
    return targets
