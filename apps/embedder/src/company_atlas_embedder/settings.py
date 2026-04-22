"""Embedder settings."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class EmbedderSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    log_level: str = Field(default="INFO")
    embedder_model: str = Field(default="sentence-transformers/all-MiniLM-L6-v2")
    embedder_dim: int = Field(default=384)
    embedder_batch_size: int = Field(default=32)
    embedder_max_texts_per_request: int = Field(default=256)


@lru_cache(maxsize=1)
def get_settings() -> EmbedderSettings:
    return EmbedderSettings()
