"""Search-specific Prometheus recorders; kept small so the pipeline can stay testable."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

_TRUE = "true"
_FALSE = "false"


def _tf(x: bool) -> str:
    return _TRUE if x else _FALSE


@dataclass(frozen=True, slots=True)
class SearchMetricsRecorder:
    """Binds the search Counter + Histogram created in setup_telemetry."""

    _req: Any
    _dur: Any

    def record(
        self,
        *,
        outcome: str,
        llm: bool,
        semantic_on: bool,
        vector_used: bool,
        duration_seconds: float,
    ) -> None:
        self._req.labels(
            outcome=outcome,
            llm=_tf(llm),
            semantic_on=_tf(semantic_on),
            vector_used=_tf(vector_used),
        ).inc()
        self._dur.labels(outcome=outcome).observe(duration_seconds)
