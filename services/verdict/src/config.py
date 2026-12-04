from __future__ import annotations

import os
from pathlib import Path

import yaml

from shared.schemas.verdict import VerdictConfig

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "verdict.yaml"


def load_verdict_config(config_path: str | Path | None = None) -> VerdictConfig:
    """Loads and validates M11 VerdictConfig from YAML (ConfigMap in Kubernetes)."""
    resolved = Path(
        config_path or os.getenv("VERDICT_CONFIG_PATH") or DEFAULT_CONFIG_PATH
    )
    if not resolved.exists():
        raise FileNotFoundError(f"Verdict config not found at {resolved}")
    raw = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    return VerdictConfig.model_validate(raw)
