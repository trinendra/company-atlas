"""Operator CLI for the API service.

Examples:
    python -m company_atlas_api.cli bootstrap-es
    python -m company_atlas_api.cli serve
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated

import typer

from company_atlas_api.core.deps import get_es
from company_atlas_api.core.logging import configure_logging
from company_atlas_api.core.settings import get_settings
from company_atlas_api.search.elasticsearch_bootstrap import ElasticsearchBootstrapper

app = typer.Typer(help="Company Atlas API operator CLI", no_args_is_help=True)


@app.command("bootstrap-es")
def bootstrap_es(
    infra_dir: Annotated[
        Path | None,
        typer.Option(
            "--infra-dir",
            envvar="COMPANY_ATLAS_INFRA_DIR",
            help="Path to infra/elasticsearch dir (defaults to repo layout).",
        ),
    ] = None,
) -> None:
    """Apply component templates, index template, ILM, and create aliases."""
    settings = get_settings()
    configure_logging(settings)

    async def _go() -> None:
        es = get_es(settings)
        try:
            bootstrapper = ElasticsearchBootstrapper(es, settings, infra_dir=infra_dir)
            await bootstrapper.run()
        finally:
            await es.close()

    asyncio.run(_go())


@app.command("serve")
def serve(
    host: str = typer.Option(None, help="Override API host."),
    port: int = typer.Option(None, help="Override API port."),
) -> None:
    """Run the API under uvicorn (useful for one-off dev runs)."""
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "company_atlas_api.main:app",
        host=host or settings.api_host,
        port=port or settings.api_port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    app()
