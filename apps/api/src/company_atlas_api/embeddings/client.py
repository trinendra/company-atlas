"""Async client for the embedder microservice with Redis-backed caching.

The client speaks HTTP and caches encoded query vectors in Redis (key =
sha1(normalized_text)) with a long TTL. At 60+ RPS the cache does all the
work; cold misses fan out to the embedder.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence

import httpx
from redis.asyncio import Redis
from tenacity import RetryError, retry, stop_after_attempt, wait_exponential

from company_atlas_api.core.errors import UpstreamError
from company_atlas_api.core.logging import get_logger

log = get_logger(__name__)

_CACHE_PREFIX = "embed:v1:"
_CACHE_TTL_SECONDS = 60 * 60 * 24 * 7


class EmbedderUnavailable(UpstreamError):
    code = "embedder_unavailable"


class EmbedderClient:
    def __init__(
        self,
        base_url: str,
        http: httpx.AsyncClient | None = None,
        redis: Redis | None = None,
        timeout_seconds: float = 3.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._http = http or httpx.AsyncClient(timeout=timeout_seconds)
        self._redis = redis
        self._timeout = timeout_seconds

    async def aclose(self) -> None:
        await self._http.aclose()

    @staticmethod
    def _cache_key(text: str) -> str:
        h = hashlib.sha1(text.strip().lower().encode("utf-8")).hexdigest()
        return f"{_CACHE_PREFIX}{h}"

    async def embed_query(self, text: str) -> list[float]:
        """Encode a single query. Cached in Redis when available."""
        t = str(text).strip() if text is not None else ""
        if not t:
            raise EmbedderUnavailable("empty embedding text", details={})
        vectors = await self.embed_batch([t])
        return vectors[0]

    async def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        """Encode many texts, caching each individually."""
        if not texts:
            return []
        keys = [self._cache_key(t) for t in texts]
        cached: dict[int, list[float]] = {}
        if self._redis is not None:
            try:
                raw = await self._redis.mget(*keys)
                for idx, value in enumerate(raw):
                    if value is not None:
                        cached[idx] = json.loads(value)
            except Exception as exc:
                log.warning("embed_cache_read_failed", error=str(exc))

        missing_indices = [i for i in range(len(texts)) if i not in cached]
        if missing_indices:
            missing_texts = [texts[i] for i in missing_indices]
            fresh = await self._remote_encode(missing_texts)
            for i, vec in zip(missing_indices, fresh, strict=True):
                cached[i] = vec
            if self._redis is not None:
                try:
                    async with self._redis.pipeline() as p:
                        for i, vec in zip(missing_indices, fresh, strict=True):
                            p.setex(keys[i], _CACHE_TTL_SECONDS, json.dumps(vec))
                        await p.execute()
                except Exception as exc:
                    log.warning("embed_cache_write_failed", error=str(exc))

        return [cached[i] for i in range(len(texts))]

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=0.2, min=0.2, max=1.0), reraise=True)
    async def _remote_encode(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            resp = await self._http.post(f"{self._base_url}/embed", json={"texts": list(texts)})
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            err_body = (exc.response.text or "")[:800]
            log.warning("embedder_http_error", status=exc.response.status_code, body=err_body)
            raise EmbedderUnavailable(
                "embedder service failed",
                details={"error": str(exc), "status": exc.response.status_code, "body": err_body},
            ) from exc
        except (httpx.TimeoutException, httpx.HTTPError, RetryError) as exc:
            log.warning("embedder_call_failed", error=str(exc))
            raise EmbedderUnavailable("embedder service failed", details={"error": str(exc)}) from exc
        body = resp.json()
        return body["vectors"]
