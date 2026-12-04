from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

_RESOLVED_FILE = Path(__file__).resolve()
DEFAULT_BUDGETS_PATH = (
    _RESOLVED_FILE.parents[3] if len(_RESOLVED_FILE.parents) > 3 else Path("/app")
) / "config" / "budgets.yaml"


class RunCapsConfig(BaseModel):
    max_tokens: int = Field(default=40000, ge=1)
    max_pages: int = Field(default=15, ge=1)
    max_steps: int = Field(default=30, ge=1)
    max_cost_usd: float = Field(default=0.15, ge=0.0)
    approval_threshold_usd: float = Field(default=0.05, ge=0.0)
    max_debate_rounds: int = Field(default=3, ge=1, le=5)
    step_timeout_seconds: int = Field(default=25, ge=1)
    max_retries: int = Field(default=2, ge=0)


class BudgetsConfig(BaseModel):
    run_caps: RunCapsConfig = Field(default_factory=RunCapsConfig)


def load_budgets_config(path: str | Path | None = None) -> BudgetsConfig:
    resolved = Path(path or os.getenv("BUDGETS_PATH") or DEFAULT_BUDGETS_PATH)
    if not resolved.exists():
        return BudgetsConfig()
    raw = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    return BudgetsConfig.model_validate(raw)
