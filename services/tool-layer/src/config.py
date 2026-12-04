from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

DEFAULT_ALLOWLIST_PATH = Path(__file__).resolve().parents[3] / "config" / "allowlist.yaml"


class DomainPolicy(BaseModel):
    requests_per_second: float = Field(default=2.0, gt=0.0)
    respect_robots_txt: bool = True


class AllowlistConfig(BaseModel):
    user_agent: str = "IdeaValidatorBot/1.0"
    cache_ttl_seconds: int = Field(default=3600, ge=1)
    domains: dict[str, DomainPolicy] = Field(default_factory=dict)


def load_allowlist_config(path: str | Path | None = None) -> AllowlistConfig:
    resolved = Path(path or os.getenv("ALLOWLIST_PATH") or DEFAULT_ALLOWLIST_PATH)
    if not resolved.exists():
        raise FileNotFoundError(f"Allowlist config not found at {resolved}")
    raw = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    return AllowlistConfig.model_validate(raw)
