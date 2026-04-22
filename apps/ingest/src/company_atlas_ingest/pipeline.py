"""Streaming ingest pipeline.

Responsibilities:
- Read the CSV row-by-row (no pandas; we cannot hold 7M rows in RAM).
- Normalize and route each row.
- Batch into chunks and submit to `ParallelBulkIndexer`.
- Persist a checkpoint every chunk so the job is resumable.
"""

from __future__ import annotations

import csv
import logging
from collections.abc import Iterator
from pathlib import Path

from elasticsearch import Elasticsearch

from company_atlas_ingest.bulk import BulkStats, ParallelBulkIndexer
from company_atlas_ingest.checkpoint import Checkpoint
from company_atlas_ingest.normalizer import NormalizedDoc, RowNormalizer

log = logging.getLogger("ingest.pipeline")


class IngestionPipeline:
    def __init__(
        self,
        client: Elasticsearch,
        index_prefix: str,
        checkpoint: Checkpoint,
        normalizer: RowNormalizer | None = None,
        chunk_size: int = 2_000,
        thread_count: int = 4,
    ) -> None:
        self._normalizer = normalizer or RowNormalizer()
        self._indexer = ParallelBulkIndexer(
            client, index_prefix, thread_count=thread_count, chunk_size=chunk_size
        )
        self._chunk_size = chunk_size
        self._checkpoint = checkpoint
        self._prefix = index_prefix

    def run(self, csv_path: Path, *, limit: int | None = None, resume: bool = True) -> BulkStats:
        """Run the ingest. Returns aggregate `BulkStats`.

        The checkpoint stores `{last_row_index, ok, failed}`.
        When resuming, rows with index <= last_row_index are skipped.
        """
        csv_path = csv_path.resolve()
        saved = self._checkpoint.load() if resume else {}
        resume_after: int = int(saved.get("last_row_index", -1))
        if resume_after >= 0:
            log.info("resuming after row_index=%d", resume_after)

        total = BulkStats(ok=int(saved.get("ok", 0)), failed=int(saved.get("failed", 0)))

        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for batch_index, (last_idx, docs) in enumerate(
                self._batched(reader, resume_after, limit), start=1
            ):
                if not docs:
                    continue
                stats = self._indexer.submit(docs)
                total.total += stats.total
                total.ok += stats.ok
                total.failed += stats.failed
                self._checkpoint.save(
                    {
                        "last_row_index": last_idx,
                        "ok": total.ok,
                        "failed": total.failed,
                        "prefix": self._prefix,
                    }
                )
                if batch_index % 10 == 0 or stats.failed:
                    log.info(
                        "chunk=%d row=%d ok=%d failed=%d total_ok=%d",
                        batch_index, last_idx, stats.ok, stats.failed, total.ok,
                    )
        return total

    def _batched(
        self,
        reader: Iterator[dict[str, str]],
        resume_after: int,
        limit: int | None,
    ) -> Iterator[tuple[int, list[NormalizedDoc]]]:
        buffer: list[NormalizedDoc] = []
        last_row: int = resume_after
        emitted = 0
        for idx, raw in enumerate(reader):
            if idx <= resume_after:
                continue
            doc = self._normalizer.normalize(raw)
            last_row = idx
            if doc is None:
                continue
            buffer.append(doc)
            emitted += 1
            if limit is not None and emitted >= limit:
                if buffer:
                    yield last_row, buffer
                    buffer = []
                return
            if len(buffer) >= self._chunk_size:
                yield last_row, buffer
                buffer = []
        if buffer:
            yield last_row, buffer
