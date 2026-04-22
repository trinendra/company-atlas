"""Application settings, loaded from environment.

All configuration flows through a single `Settings` object (via
`pydantic-settings`) so the rest of the codebase never reads
environment variables directly. This keeps tests hermetic and makes
runtime behavior trivially overridable.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the API service.

    Values are loaded (in order of precedence) from:
      1. Environment variables
      2. `.env` file at the repository root
      3. Defaults declared below

    The object is immutable at runtime; call `get_settings.cache_clear()`
    in tests if you need to rebind values.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    env: str = Field(default="local", description="Deployment environment identifier.")
    log_level: str = Field(default="INFO")
    service_namespace: str = Field(default="company-atlas")

    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    api_cors_origins: str = Field(default="http://localhost:3000")
    api_rate_limit_rps: int = Field(default=120)

    es_hosts: str = Field(default="http://localhost:9200")
    es_username: str | None = None
    es_password: str | None = None
    es_index_prefix: str = Field(default="companies")
    es_request_timeout: int = Field(default=30)

    redis_url: str = Field(default="redis://localhost:6379/0")

    embedder_url: str = Field(default="http://localhost:8100")
    embedder_dim: int = Field(default=384)

    openai_api_key: str | None = None
    openai_model: str = Field(default="gpt-4o-mini")
    llm_cache_ttl_seconds: int = Field(default=86_400)
    llm_timeout_seconds: float = Field(default=5.0)

    feature_llm_query_understanding: bool = Field(default=True)
    # Default off so semantic is only enabled when explicitly requested (X-Features: semantic)
    # or via env override.
    feature_semantic_rerank: bool = Field(default=False)

    otel_exporter_otlp_endpoint: str | None = None
    otel_service_name: str = Field(default="company-atlas-api")
    prometheus_metrics_path: str = Field(default="/metrics")

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.api_cors_origins.split(",") if o.strip()]

    @property
    def es_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.es_hosts.split(",") if h.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a process-wide cached Settings instance."""
    return Settings()
