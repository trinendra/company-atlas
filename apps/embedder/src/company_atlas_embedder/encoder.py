"""Thin object wrapper around `sentence-transformers`.

The wrapper exists so the FastAPI layer is testable without pulling
in the heavy torch model in unit tests: a fake Encoder can be injected.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence

import numpy as np


class Encoder(ABC):
    """Encode texts into unit-norm dense vectors."""

    @property
    @abstractmethod
    def dim(self) -> int: ...

    @abstractmethod
    def encode(self, texts: Sequence[str]) -> np.ndarray: ...


class SentenceTransformersEncoder(Encoder):
    def __init__(self, model_name: str, expected_dim: int, batch_size: int) -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model_name)
        self._batch_size = batch_size
        actual = self._model.get_sentence_embedding_dimension()
        if actual != expected_dim:
            raise RuntimeError(
                f"Model '{model_name}' returns dim={actual}, but EMBEDDER_DIM={expected_dim}."
            )
        self._dim = actual

    @property
    def dim(self) -> int:
        return self._dim

    def encode(self, texts: Sequence[str]) -> np.ndarray:
        vecs = self._model.encode(
            list(texts),
            batch_size=self._batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vecs.astype(np.float32, copy=False)


class FakeEncoder(Encoder):
    """Deterministic, cheap encoder for tests."""

    def __init__(self, dim: int = 16) -> None:
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    def encode(self, texts: Sequence[str]) -> np.ndarray:
        out = np.zeros((len(texts), self._dim), dtype=np.float32)
        for i, t in enumerate(texts):
            rng = np.random.default_rng(abs(hash(t)) % (2**32))
            v = rng.standard_normal(self._dim).astype(np.float32)
            v /= np.linalg.norm(v) or 1.0
            out[i] = v
        return out
