"""Scroll Elasticsearch, embed document text, bulk-update the `embedding` field."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx
from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk

from company_atlas_ingest.settings import IngestSettings

log = logging.getLogger(__name__)

_SCROLL = "3m"
# ES scroll page size; embed HTTP calls are further split by backfill_embed_chunk.
_DEFAULT_BATCH = 32
_MAX_EMBED_BATCH = 256
_MAX_TEXT_CHARS = 5000


@dataclass
class BackfillStats:
    scanned: int = 0
    updated: int = 0
    bulk_errors: int = 0
    embed_errors: int = 0


def _es(settings: IngestSettings) -> Elasticsearch:
    http_auth = (settings.es_username, settings.es_password) if settings.es_username and settings.es_password else None
    return Elasticsearch(
        hosts=settings.es_hosts_list,
        basic_auth=http_auth,
        request_timeout=120,
    )


def _doc_text(source: dict[str, Any]) -> str:
    name = (source.get("name") or "").strip()
    ind = (source.get("industry") or "").strip()
    dom = (source.get("domain") or "").strip()
    parts = [p for p in (name, ind, dom) if p]
    t = " ".join(parts).lower()
    out = t or name or "unknown"
    if len(out) > _MAX_TEXT_CHARS:
        return out[: _MAX_TEXT_CHARS - 1] + "…"
    return out


def _embed_batch(
    client: httpx.Client,
    base: str,
    texts: list[str],
    *,
    chunk: int,
) -> list[list[float]]:
    """Call /embed in smaller chunks to avoid OOM/500 in the embedder (torch batch memory)."""
    if not texts:
        return []
    if chunk < 1:
        chunk = 8
    url = f"{base.rstrip('/')}/embed"
    all_vecs: list[list[float]] = []
    for i in range(0, len(texts), chunk):
        part = texts[i : i + chunk]
        r = client.post(url, json={"texts": part}, headers={"Content-Type": "application/json"})
        if r.status_code >= 400:
            body = (r.text or "")[:2000]
            log.error(
                "embedder_http_error status=%s n_texts=%s body=%s",
                r.status_code,
                len(part),
                body,
            )
        r.raise_for_status()
        data = r.json()
        all_vecs.extend(data["vectors"])
    return all_vecs


def run_backfill(
    settings: IngestSettings,
    *,
    index: str,
    limit: int | None,
    batch: int = _DEFAULT_BATCH,
) -> BackfillStats:
    if batch < 1 or batch > _MAX_EMBED_BATCH:
        raise ValueError(f"batch must be 1..{_MAX_EMBED_BATCH}")
    stats = BackfillStats()
    es = _es(settings)
    q: dict[str, Any] = {"bool": {"must_not": [{"exists": {"field": "embedding"}}]}}
    batch = min(batch, _MAX_EMBED_BATCH)

    scroll_id: str | None = None
    try:
        with httpx.Client(timeout=120.0) as http:
            base = settings.embedder_url
            while True:
                if scroll_id is None:
                    resp = es.search(
                        index=index,
                        query=q,
                        size=batch,
                        scroll=_SCROLL,
                        _source=["name", "industry", "domain"],
                    )
                else:
                    resp = es.scroll(scroll_id=scroll_id, scroll=_SCROLL)
                scroll_id = resp.get("_scroll_id")
                raw_hits = (resp or {}).get("hits", {}) or {}
                hits = raw_hits.get("hits", []) or []
                if not hits:
                    break
                if limit is not None and stats.updated >= limit:
                    break

                to_process: list[dict[str, Any]] = []
                for h in hits:
                    if limit is not None and stats.updated + len(to_process) >= limit:
                        break
                    to_process.append(h)
                if not to_process:
                    break

                sources = [(h.get("_source") or {}) for h in to_process]
                texts = [_doc_text(s) for s in sources]
                try:
                    vectors = _embed_batch(http, base, texts, chunk=settings.backfill_embed_chunk)
                except (httpx.HTTPError, KeyError) as exc:
                    # stdlib logging does not support structlog-style keyword args.
                    log.error("embedder_failed: %s", exc, exc_info=True)
                    stats.embed_errors += 1
                    raise
                if len(vectors) != len(to_process):
                    raise RuntimeError("embedder returned a different number of vectors than documents")

                actions: list[dict[str, Any]] = []
                for h, vec in zip(to_process, vectors, strict=True):
                    doc_idx = h.get("_index")
                    doc_id = h.get("_id")
                    if not doc_idx or doc_id is None:
                        continue
                    actions.append(
                        {
                            "_op_type": "update",
                            "_index": doc_idx,
                            "_id": str(doc_id),
                            "doc": {"embedding": vec},
                        }
                    )
                if not actions:
                    if not scroll_id:
                        break
                    continue
                stats.scanned += len(actions)
                n_ok, errs = bulk(
                    es,
                    actions,
                    raise_on_error=False,
                    stats_only=True,
                    request_timeout=120,
                )
                stats.updated += n_ok
                if isinstance(errs, int):
                    stats.bulk_errors += errs
                else:
                    stats.bulk_errors += len(errs) if errs else 0

                if limit is not None and stats.updated >= limit:
                    break
                if not scroll_id:
                    break
    finally:
        if scroll_id:
            try:
                es.clear_scroll(scroll_id=scroll_id)
            except Exception:  # noqa: BLE001
                pass
        es.close()
    return stats
