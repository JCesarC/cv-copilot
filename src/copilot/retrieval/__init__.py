"""Hybrid retrieval: full-text search and pgvector, merged with RRF."""

from copilot.retrieval.embedding import Embedder, LocalEmbedder
from copilot.retrieval.search import RetrievedFact, retrieve_facts, search_facts

__all__ = ["Embedder", "LocalEmbedder", "RetrievedFact", "retrieve_facts", "search_facts"]
