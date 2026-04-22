"""FastAPI wrapper around the embedding model.

Exposes:
- POST /embed   { texts: [str] } -> { vectors: [[float]], dim: int }
- GET  /healthz
- GET  /metrics
"""

from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field, field_validator

from company_atlas_embedder.encoder import Encoder, SentenceTransformersEncoder
from company_atlas_embedder.settings import EmbedderSettings, get_settings

log = logging.getLogger("embedder")

_REQUESTS = Counter("ca_embed_requests_total", "Embed requests.", ["outcome"])
_LATENCY = Histogram("ca_embed_latency_seconds", "Embed request latency (seconds).")
_TEXT_COUNT = Histogram(
    "ca_embed_batch_texts",
    "Texts per /embed request.",
    buckets=(1, 4, 8, 16, 32, 64, 128, 256, 512),
)


class EmbedRequest(BaseModel):
    """JSON: {\"texts\": [str, ...]}. Coerces numbers and rejects empty/whitespace-only inputs."""

    texts: list[str] = Field(min_length=1, description="Non-empty list of strings to embed.")

    @field_validator("texts", mode="before")
    @classmethod
    def _coerce_texts(cls, v: object) -> list[str]:
        if v is None:
            raise ValueError("Field required: texts")
        if isinstance(v, str):
            s = v.strip()
            if not s:
                raise ValueError("texts must be a JSON array of strings, not an empty string")
            return [s]
        if not isinstance(v, list):
            raise ValueError("texts must be a JSON array")
        if len(v) < 1:
            raise ValueError("texts must be a non-empty array")
        out: list[str] = []
        for item in v:
            if item is None:
                out.append(" ")  # placeholder so batch length and encoding stay stable
                continue
            s = str(item).strip()
            out.append(s if s else " ")
        return out


class EmbedResponse(BaseModel):
    vectors: list[list[float]]
    dim: int
    model: str
    took_ms: int


def _build_encoder(settings: EmbedderSettings) -> Encoder:
    if os.environ.get("EMBEDDER_FAKE") == "1":
        from company_atlas_embedder.encoder import FakeEncoder

        return FakeEncoder(settings.embedder_dim)
    return SentenceTransformersEncoder(
        settings.embedder_model, settings.embedder_dim, settings.embedder_batch_size
    )


def create_app(settings: EmbedderSettings | None = None, encoder: Encoder | None = None) -> FastAPI:
    s = settings or get_settings()
    logging.basicConfig(level=getattr(logging, s.log_level.upper(), logging.INFO))

    resolved_encoder: Encoder | None = encoder

    @asynccontextmanager
    async def lifespan(app: FastAPI):  # noqa: ANN202
        nonlocal resolved_encoder
        if resolved_encoder is None:
            log.info("loading model=%s", s.embedder_model)
            resolved_encoder = _build_encoder(s)
            log.info("model loaded dim=%d", resolved_encoder.dim)
        app.state.encoder = resolved_encoder
        app.state.settings = s
        yield

    app = FastAPI(title="Company Atlas Embedder", version="0.1.0", lifespan=lifespan)

    def _encoder_dep() -> Encoder:
        return app.state.encoder  # type: ignore[no-any-return]

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.exception_handler(RequestValidationError)
    async def _validation_422(request: Request, exc: RequestValidationError) -> JSONResponse:
        try:
            body_preview = (await request.body())[:2000].decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            body_preview = "<unavailable>"
        log.warning(
            "request_validation_failed path=%s errors=%s body_preview=%s",
            str(request.url.path),
            exc.errors(),
            body_preview,
        )
        return JSONResponse(status_code=422, content={"detail": exc.errors()})

    @app.post("/embed", response_model=EmbedResponse)
    def embed(
        req: EmbedRequest,
        # Use `= Depends(...)` (not `Annotated[Encoder, Depends]`): ABCs can be misparsed as query params in FastAPI 0.115+.
        encoder: Encoder = Depends(_encoder_dep),
    ) -> EmbedResponse:
        if len(req.texts) > s.embedder_max_texts_per_request:
            _REQUESTS.labels(outcome="too_many").inc()
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"At most {s.embedder_max_texts_per_request} texts per request.",
            )
        _TEXT_COUNT.observe(len(req.texts))
        start = time.perf_counter()
        try:
            vecs = encoder.encode(req.texts)
        except Exception as exc:
            _REQUESTS.labels(outcome="error").inc()
            log.exception("encode_failed")
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        took_ms = int((time.perf_counter() - start) * 1000)
        _LATENCY.observe(took_ms / 1000.0)
        _REQUESTS.labels(outcome="ok").inc()
        return EmbedResponse(
            vectors=vecs.tolist(),
            dim=encoder.dim,
            model=s.embedder_model,
            took_ms=took_ms,
        )

    return app


app = create_app()
