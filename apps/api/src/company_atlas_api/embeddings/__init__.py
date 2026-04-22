"""Embeddings subpackage: client to the embedder microservice."""

from company_atlas_api.embeddings.client import EmbedderClient, EmbedderUnavailable

__all__ = ["EmbedderClient", "EmbedderUnavailable"]
