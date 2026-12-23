from collections.abc import Iterator, Sequence
from pathlib import Path

import numpy as np
import pytest

from copilot.retrieval.embedding import CACHE_VARIABLE, LocalEmbedder, model_cache


class ModelStub:
    def __init__(self) -> None:
        self.received: list[str] = []

    def embed(self, texts: Sequence[str]) -> Iterator[np.ndarray]:
        self.received += texts
        return (np.array([1.0, 0.0], dtype=np.float32) for _ in texts)


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> ModelStub:
    stub = ModelStub()
    monkeypatch.setattr(LocalEmbedder, "_model", stub)
    return stub


def test_only_queries_carry_the_instruction(model: ModelStub) -> None:
    embedder = LocalEmbedder()

    assert embedder.embed_documents(["A fact"]) == [[1.0, 0.0]]
    assert embedder.embed_queries(["Python"]) == [[1.0, 0.0]]

    assert model.received == [
        "A fact",
        "Instruct: Given a job requirement, retrieve the career facts that support it\n"
        "Query:Python",
    ]


def test_nothing_to_embed_does_not_load_the_model() -> None:
    embedder = LocalEmbedder()

    assert embedder.embed_documents([]) == []
    assert embedder.embed_queries([]) == []
    assert "_model" not in vars(embedder)


def test_model_is_kept_out_of_the_temporary_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(CACHE_VARIABLE, raising=False)
    assert model_cache() == Path.home() / ".cache" / "cv-copilot" / "models"

    monkeypatch.setenv(CACHE_VARIABLE, "/models")
    assert model_cache() == Path("/models")
