"""HTTP middleware: request id, timing + metrics."""

from __future__ import annotations

import time
import uuid

import structlog
from fastapi import FastAPI, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Ensures every request has a stable `request_id` bound to logging context."""

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.unbind_contextvars("request_id")
        response.headers["X-Request-Id"] = request_id
        return response


class MetricsMiddleware(BaseHTTPMiddleware):
    """Record per-request Prometheus metrics.

    We resolve the route's `path` (the template, not the raw URL) so
    cardinality stays bounded.
    """

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        start = time.perf_counter()
        response: Response | None = None
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            duration = time.perf_counter() - start
            app: FastAPI = request.app
            path = _route_template(request) or request.url.path
            counter = getattr(app.state, "metric_http_requests", None)
            hist = getattr(app.state, "metric_http_duration", None)
            if counter is not None:
                counter.labels(method=request.method, path=path, status=str(status)).inc()
            if hist is not None:
                hist.labels(method=request.method, path=path).observe(duration)


def _route_template(request: Request) -> str | None:
    route = request.scope.get("route")
    return getattr(route, "path", None)
