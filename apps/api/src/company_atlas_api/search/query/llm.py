"""OpenAI-based query understanding.

Uses `gpt-4o-mini` with a strict JSON schema (function-call style) to
parse free-form text like "tech companies in california" into a
`StructuredQuery`. Results are cached in Redis by sha1 of the
normalized query, with a long TTL. The stage is a pure function of
(query, model, schema_version) from the caller's point of view.

The stage:
- is a no-op when no `OPENAI_API_KEY` is configured (raises so the
  chain can fall back to deterministic expansion),
- times out quickly (default 5s) so the API is never held hostage,
- never drops explicit user filters; the LLM *adds* to them.
"""

from __future__ import annotations

import asyncio
import hashlib
import json

from openai import APIError, APITimeoutError, AsyncOpenAI, RateLimitError
from redis.asyncio import Redis

from company_atlas_api.core.errors import UpstreamError
from company_atlas_api.core.logging import get_logger
from company_atlas_api.domain.enums import SizeBucket
from company_atlas_api.domain.models import SearchQuery, StructuredQuery
from company_atlas_api.search.query.base import QueryUnderstanding
from company_atlas_api.search.query.synonyms import SynonymExpander

log = get_logger(__name__)

_CACHE_PREFIX = "llmqu:v1:"
_SCHEMA_VERSION = "1"

_SYSTEM_PROMPT = """You parse short company-search queries into JSON filters.
Return ONLY valid JSON matching the provided schema.
- `intent_text` is a short paraphrase of the user's core intent (1-6 words).
- `industries` is a list of ALL plausible industry labels that match, using
  lowercased values like "information technology and services", "software",
  "financial services", "biotechnology", "healthcare", "marketing and advertising".
- `countries` is a list of ISO-3166-1 alpha-2 country codes (e.g. "us","in").
- `region` is a state/province like "california", or null.
- `city` is a city like "san francisco", or null.
- Never invent years or employee counts unless the user explicitly states them.
- If nothing is expressed, use empty lists / nulls. Do not guess."""


_JSON_SCHEMA: dict = {
    "name": "structured_query",
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "intent_text": {"type": ["string", "null"]},
            "industries": {"type": "array", "items": {"type": "string"}},
            "countries": {"type": "array", "items": {"type": "string", "minLength": 2, "maxLength": 2}},
            "region": {"type": ["string", "null"]},
            "city": {"type": ["string", "null"]},
            "founded_from": {"type": ["integer", "null"]},
            "founded_to": {"type": ["integer", "null"]},
            "employees_min": {"type": ["integer", "null"]},
            "employees_max": {"type": ["integer", "null"]},
        },
        "required": [
            "intent_text",
            "industries",
            "countries",
            "region",
            "city",
            "founded_from",
            "founded_to",
            "employees_min",
            "employees_max",
        ],
    },
    "strict": True,
}


class LlmQueryUnderstanding(QueryUnderstanding):
    def __init__(
        self,
        client: AsyncOpenAI,
        model: str,
        *,
        redis: Redis | None = None,
        cache_ttl_seconds: int = 86_400,
        timeout_seconds: float = 5.0,
        synonyms: SynonymExpander | None = None,
    ) -> None:
        self._client = client
        self._model = model
        self._redis = redis
        self._cache_ttl = cache_ttl_seconds
        self._timeout = timeout_seconds
        self._synonyms = synonyms or SynonymExpander()

    async def understand(self, query: SearchQuery) -> StructuredQuery:
        user_text = (query.q or "").strip()
        base = StructuredQuery.from_filters(query.q, query.filters)
        if not user_text:
            return base

        cache_key = self._cache_key(user_text)
        cached = await self._cache_get(cache_key)
        if cached is not None:
            return self._merge(base, cached)

        payload = await self._call_llm(user_text)
        await self._cache_put(cache_key, payload)
        return self._merge(base, payload)

    # ---------- internals ----------

    @staticmethod
    def _cache_key(user_text: str) -> str:
        h = hashlib.sha1(f"{_SCHEMA_VERSION}:{user_text.lower()}".encode()).hexdigest()
        return f"{_CACHE_PREFIX}{h}"

    async def _cache_get(self, key: str) -> dict | None:
        if self._redis is None:
            return None
        try:
            raw = await self._redis.get(key)
        except Exception as exc:
            log.warning("llm_cache_read_failed", error=str(exc))
            return None
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except Exception:
            return None

    async def _cache_put(self, key: str, payload: dict) -> None:
        if self._redis is None:
            return
        try:
            await self._redis.setex(key, self._cache_ttl, json.dumps(payload))
        except Exception as exc:
            log.warning("llm_cache_write_failed", error=str(exc))

    async def _call_llm(self, user_text: str) -> dict:
        try:
            resp = await asyncio.wait_for(
                self._client.chat.completions.create(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user", "content": user_text},
                    ],
                    response_format={"type": "json_schema", "json_schema": _JSON_SCHEMA},
                    temperature=0,
                ),
                timeout=self._timeout,
            )
        except (APITimeoutError, RateLimitError, APIError, asyncio.TimeoutError) as exc:
            raise UpstreamError("openai unavailable", details={"error": str(exc)}) from exc

        msg = resp.choices[0].message.content or "{}"
        try:
            return json.loads(msg)
        except Exception as exc:
            raise UpstreamError("openai returned invalid JSON", details={"raw": msg[:200]}) from exc

    def _merge(self, base: StructuredQuery, payload: dict) -> StructuredQuery:
        """Combine explicit user filters with LLM-inferred ones, never dropping the former."""
        industries = list(base.industries)
        for i in payload.get("industries") or []:
            if i and i not in industries:
                industries.append(i)

        countries = list(base.countries)
        for c in payload.get("countries") or []:
            if c and c.lower() not in countries:
                countries.append(c.lower())

        city = base.city or (payload.get("city") or None)
        region = base.region or (payload.get("region") or None)

        size_ranges = list(base.size_ranges)
        if not size_ranges and payload.get("employees_min") is not None:
            if payload["employees_min"] >= 10001:
                size_ranges.append(SizeBucket.ENTERPRISE)

        result = base.model_copy(
            update={
                "intent_text": payload.get("intent_text") or base.intent_text,
                "industries": industries,
                "countries": countries,
                "city": city,
                "region": region,
                "founded_from": base.founded_from or payload.get("founded_from"),
                "founded_to": base.founded_to or payload.get("founded_to"),
                "employees_min": base.employees_min or payload.get("employees_min"),
                "employees_max": base.employees_max or payload.get("employees_max"),
                "size_ranges": size_ranges,
                "expanded_terms": industries,
            }
        )
        # Deterministic expander on top, so we still help when LLM returns an empty industry list.
        return self._synonyms.expand(result, base.intent_text)
