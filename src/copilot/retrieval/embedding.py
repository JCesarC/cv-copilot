"""Text embeddings, computed on this machine (docs/adr/0001-local-embeddings.md)."""

import os
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from fastembed import TextEmbedding

MODEL = "Qwen/Qwen3-Embedding-0.6B-Q"
"""Changing it takes a migration and embedding every row again."""

QUERY_PREFIX = (
    "Instruct: Given a job requirement, retrieve the career facts that support it\nQuery:"
)
"""The model expects an instruction before a query and nothing before a document."""

CACHE_VARIABLE = "FASTEMBED_CACHE_PATH"


class Embedder(Protocol):
    """Turns texts into unit vectors of `copilot.db.models.EMBEDDING_DIMENSIONS` numbers."""

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed facts or variants."""

    def embed_queries(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed job requirements."""


class LocalEmbedder:
    """The model of ADR 0001. It is loaded on first use, and downloaded the first time (1.1 GB)."""

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        return [vector.tolist() for vector in self._model.embed(texts)]

    def embed_queries(self, texts: Sequence[str]) -> list[list[float]]:
        return self.embed_documents([QUERY_PREFIX + text for text in texts])

    @cached_property
    def _model(self) -> "TextEmbedding":
        # Importing FastEmbed takes a moment, and most commands do not need it.
        from fastembed import TextEmbedding

        return TextEmbedding(MODEL, cache_dir=str(model_cache()))


def model_cache() -> Path:
    """Where the model is kept. The default of FastEmbed is a temporary folder that gets emptied."""
    configured = os.environ.get(CACHE_VARIABLE)
    return Path(configured) if configured else Path.home() / ".cache" / "cv-copilot" / "models"
