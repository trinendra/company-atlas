"""Shared pytest fixtures."""

from __future__ import annotations

import os
import sys

import pytest

# Ensure deterministic settings in tests (no .env bleed).
os.environ.setdefault("OPENAI_API_KEY", "")
os.environ.setdefault("ES_HOSTS", "http://localhost:9200")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("FEATURE_LLM_QUERY_UNDERSTANDING", "false")

# Allow imports from sibling packages without installing them.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


@pytest.fixture(autouse=True)
def _reset_settings_cache():
    """Ensure Settings is not cached across tests with different envs."""
    from company_atlas_api.core.settings import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
