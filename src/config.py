"""Package-level config loader for talent-credit-score."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

_DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config" / "universe.yaml"


def load_config(path: str | os.PathLike[str] | None = None):
    cfg_path = Path(path) if path else _DEFAULT_PATH
    with open(cfg_path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)
