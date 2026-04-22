"""Structured JSON logging via structlog.

Every log line includes `service`, `env`, plus OpenTelemetry trace ids
(when a span is active) so logs correlate with traces in Jaeger/Grafana.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog
from structlog.contextvars import merge_contextvars
from structlog.processors import CallsiteParameter, CallsiteParameterAdder

from company_atlas_api.core.settings import Settings


def _otel_trace_injector(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    """Attach the current OTel span's trace/span id to every log event."""
    try:
        from opentelemetry.trace import INVALID_SPAN, format_span_id, format_trace_id, get_current_span

        span = get_current_span()
        if span is not INVALID_SPAN:
            ctx = span.get_span_context()
            if ctx.is_valid:
                event_dict["trace_id"] = format_trace_id(ctx.trace_id)
                event_dict["span_id"] = format_span_id(ctx.span_id)
    except Exception:
        pass
    return event_dict


def configure_logging(settings: Settings) -> None:
    """Configure stdlib + structlog. Safe to call multiple times."""
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    shared_processors: list[structlog.types.Processor] = [
        merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        CallsiteParameterAdder(
            parameters={CallsiteParameter.MODULE, CallsiteParameter.FUNC_NAME, CallsiteParameter.LINENO}
        ),
        _otel_trace_injector,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )

    logging.basicConfig(level=level, stream=sys.stdout, format="%(message)s", force=True)
    for noisy in ("uvicorn.access", "elastic_transport", "httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    structlog.contextvars.bind_contextvars(service=settings.otel_service_name, env=settings.env)


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name) if name else structlog.get_logger()
