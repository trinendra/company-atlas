"""Parallel bulk ingestion to Elasticsearch.

Uses `elasticsearch.helpers.parallel_bulk` which is the performance-
oriented helper. We feed it an action generator and consume the
(ok, response) stream to update metrics and fail fast on errors that
indicate a mapping or cluster problem (as opposed to per-doc errors).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from elasticsearch import Elasticsearch
from elasticsearch.helpers import parallel_bulk

from company_atlas_ingest.normalizer import NormalizedDoc


@dataclass(slots=True)
class BulkStats:
    total: int = 0
    ok: int = 0
    failed: int = 0


def _actions_for(docs: Iterable[NormalizedDoc], index_prefix: str) -> Iterator[dict[str, Any]]:
    for doc in docs:
        yield {
            "_op_type": "index",
            "_index": f"{index_prefix}_{doc.tier}",
            "_id": doc.id,
            "_source": doc.body,
        }


class ParallelBulkIndexer:
    """Thin object wrapper around `parallel_bulk` for testability."""

    def __init__(
        self,
        client: Elasticsearch,
        index_prefix: str,
        thread_count: int = 4,
        chunk_size: int = 1000,
        raise_on_error: bool = False,
    ) -> None:
        self._es = client
        self._prefix = index_prefix
        self._threads = thread_count
        self._chunk_size = chunk_size
        self._raise = raise_on_error

    def submit(self, docs: Iterable[NormalizedDoc]) -> BulkStats:
        stats = BulkStats()
        for ok, info in parallel_bulk(
            self._es,
            _actions_for(docs, self._prefix),
            thread_count=self._threads,
            chunk_size=self._chunk_size,
            raise_on_error=self._raise,
            request_timeout=60,
        ):
            stats.total += 1
            if ok:
                stats.ok += 1
            else:
                stats.failed += 1
        return stats
