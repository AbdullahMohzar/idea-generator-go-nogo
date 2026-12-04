from __future__ import annotations

import os
from pathlib import Path

import yaml

from shared.schemas.scoring import DimensionName, RubricDefinition

DEFAULT_RUBRICS_DIR = Path(__file__).resolve().parents[3] / "rubrics"


def load_rubrics(rubrics_dir: str | Path | None = None) -> dict[DimensionName, RubricDefinition]:
    resolved = Path(rubrics_dir or os.getenv("RUBRICS_DIR") or DEFAULT_RUBRICS_DIR)
    if not resolved.exists():
        raise FileNotFoundError(f"Rubrics directory not found at {resolved}")

    loaded: dict[DimensionName, RubricDefinition] = {}
    for path in sorted(resolved.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        rubric = RubricDefinition.model_validate(raw)
        existing = loaded.get(rubric.dimension)
        if existing is None or rubric.version > existing.version:
            loaded[rubric.dimension] = rubric
    return loaded
