"""Ingestion settings."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class IngestSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    es_hosts: str = Field(default="http://localhost:9200")
    es_username: str | None = None
    es_password: str | None = None
    es_index_prefix: str = Field(default="companies")
    log_level: str = Field(default="INFO")
    embedder_url: str = Field(
        default="http://localhost:8100",
        description="HTTP base URL for POST /embed (e.g. http://embedder:8100 in Docker).",
    )
    # Max texts per single POST /embed during backfill; smaller = less RAM in embedder (avoids 500 OOM).
    backfill_embed_chunk: int = Field(default=8, ge=1, le=256)

    @property
    def es_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.es_hosts.split(",") if h.strip()]


@lru_cache(maxsize=1)
def get_settings() -> IngestSettings:
    return IngestSettings()
