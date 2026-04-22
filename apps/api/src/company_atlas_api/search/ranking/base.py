"""Reranker interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Reranker(ABC):
    @abstractmethod
    def rerank(self, hits: list[dict[str, Any]], query_vector: list[float] | None) -> list[dict[str, Any]]: ...


class IdentityReranker(Reranker):
    def rerank(self, hits: list[dict[str, Any]], query_vector: list[float] | None) -> list[dict[str, Any]]:
        return hits
