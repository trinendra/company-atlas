"""Typer-based CLI."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

import typer
from elasticsearch import Elasticsearch
from rich.console import Console

from company_atlas_ingest.checkpoint import Checkpoint
from company_atlas_ingest.backfill_embeddings import run_backfill
from company_atlas_ingest.pipeline import IngestionPipeline
from company_atlas_ingest.settings import IngestSettings, get_settings

app = typer.Typer(help="Company Atlas ingestion CLI", no_args_is_help=True)
console = Console()


def _es(settings: IngestSettings) -> Elasticsearch:
    http_auth = (settings.es_username, settings.es_password) if settings.es_username and settings.es_password else None
    return Elasticsearch(
        hosts=settings.es_hosts_list,
        basic_auth=http_auth,
        request_timeout=60,
    )


@app.command("ingest")
def ingest(
    input: Annotated[Path, typer.Option("--input", "-i", exists=True, readable=True, help="CSV file path.")],
    limit: Annotated[int | None, typer.Option("--limit", help="Stop after N accepted rows.")] = None,
    chunk_size: Annotated[int, typer.Option(help="Rows per bulk submission.")] = 2_000,
    threads: Annotated[int, typer.Option(help="Bulk worker threads.")] = 4,
    resume: Annotated[bool, typer.Option(help="Resume from last checkpoint.")] = True,
    checkpoint_path: Annotated[
        Path, typer.Option("--checkpoint", help="Checkpoint JSON path.")
    ] = Path("data/checkpoints/ingest.json"),
) -> None:
    """Ingest a CSV file into the company_atlas Elasticsearch tiered indices."""
    settings = get_settings()
    logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO), format="%(message)s")
    client = _es(settings)
    pipeline = IngestionPipeline(
        client,
        index_prefix=settings.es_index_prefix,
        checkpoint=Checkpoint(checkpoint_path),
        chunk_size=chunk_size,
        thread_count=threads,
    )
    try:
        stats = pipeline.run(input, limit=limit, resume=resume)
    finally:
        client.close()

    console.print(
        f"[bold green]Ingest complete.[/] total={stats.total} ok={stats.ok} failed={stats.failed}"
    )


@app.command("backfill-embeddings")
def backfill_embeddings(
    index: Annotated[str, typer.Option("--index", help="Index or alias to scan (e.g. companies_all).")] = "companies_all",
    limit: Annotated[
        int | None,
        typer.Option("--limit", help="Max documents to update; omit = until scroll completes."),
    ] = None,
    batch: Annotated[int, typer.Option(help="Documents per scroll + embed call (1–256; lower if embedder OOM/500).")] = 32,
    embed_chunk: Annotated[
        int,
        typer.Option(help="Texts per single POST /embed; use 4–8 if embedder returns 500 (OOM)."),
    ] = 8,
) -> None:
    """Set `embedding` on documents that do not have it, using the embedder service."""
    settings = get_settings().model_copy(update={"backfill_embed_chunk": embed_chunk})
    logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO), format="%(message)s")
    console.print(
        f"[bold]Backfill[/] index=[cyan]{index}[/] limit={limit} batch={batch} "
        f"embed_chunk={settings.backfill_embed_chunk} embedder={settings.embedder_url}"
    )
    stats = run_backfill(settings, index=index, limit=limit, batch=batch)
    console.print(
        f"[bold green]Done.[/] scanned={stats.scanned} updated={stats.updated} "
        f"bulk_errors={stats.bulk_errors} embed_errors={stats.embed_errors}"
    )


@app.command("truncate")
def truncate() -> None:
    """Delete all company indices (DESTRUCTIVE, for local dev)."""
    settings = get_settings()
    client = _es(settings)
    try:
        for pattern in (f"{settings.es_index_prefix}_*",):
            client.indices.delete(index=pattern, ignore_unavailable=True)
    finally:
        client.close()
    console.print("[bold red]Truncated.[/]")


if __name__ == "__main__":
    app()
