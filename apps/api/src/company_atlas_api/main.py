"""FastAPI application entrypoint.

`main:app` is what uvicorn boots. The function `create_app` exists
separately so tests can instantiate the app with a custom Settings.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from company_atlas_api import __version__
from company_atlas_api.api.health import router as health_router
from company_atlas_api.api.search import router as search_router
from company_atlas_api.api.tags import router as tags_router
from company_atlas_api.core.errors import register_exception_handlers
from company_atlas_api.core.logging import configure_logging, get_logger
from company_atlas_api.core.middleware import MetricsMiddleware, RequestIdMiddleware
from company_atlas_api.core.settings import Settings, get_settings
from company_atlas_api.core.telemetry import setup_telemetry


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or get_settings()
    configure_logging(s)
    log = get_logger("app.startup")

    @asynccontextmanager
    async def lifespan(app: FastAPI):  # noqa: ANN202
        log.info("startup", version=__version__, env=s.env)
        yield
        log.info("shutdown")

    app = FastAPI(
        title="Company Atlas Search API",
        version=__version__,
        description="Multi-country company search with BM25 + hybrid semantic rerank.",
        lifespan=lifespan,
        default_response_class=_orjson_default(),
    )
    app.state.settings = s

    limiter = Limiter(key_func=get_remote_address, default_limits=[f"{s.api_rate_limit_rps}/second"])
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)

    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(RequestIdMiddleware)

    register_exception_handlers(app)
    setup_telemetry(app, s)

    app.include_router(health_router)
    app.include_router(search_router)
    app.include_router(tags_router)

    return app


def _orjson_default():
    try:
        from fastapi.responses import ORJSONResponse

        return ORJSONResponse
    except Exception:
        from fastapi.responses import JSONResponse

        return JSONResponse


async def _rate_limit_handler(_, exc):  # noqa: ANN001
    from fastapi.responses import JSONResponse

    return JSONResponse(
        status_code=429,
        content={"error": {"code": "rate_limited", "message": str(exc.detail)}},
    )


app = create_app()
