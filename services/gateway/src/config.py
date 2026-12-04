from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class GatewaySettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    database_url: str = Field(
        default="postgresql+asyncpg://idea_user:change_me_local_dev@postgres:5432/idea_validator",
    )
    redis_url: str = Field(default="redis://redis:6379/0")
    jwt_secret: str = Field(
        default="dev-only-jwt-secret-change-me-32-chars",
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    rate_limit_requests: int = 60
    rate_limit_window_seconds: int = 60
    cache_ttl_seconds: int = 300
    cors_origins: str = "*"
    verdict_url: str = Field(default="http://verdict:8000")
    orchestrator_url: str = Field(default="http://orchestrator:8000")
    agentops_url: str = Field(default="http://agentops:8000")
    rubric_version: str = Field(default="r1")
    engine_version: str = Field(default="m11@v1")

    @property
    def cors_origin_list(self) -> list[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]
