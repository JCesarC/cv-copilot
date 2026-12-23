"""Embeddings of the fact base."""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from copilot.db import models
from copilot.retrieval.embedding import Embedder


def fact_document(fact: models.Fact) -> str:
    """The text that represents a fact: what `facts.tsv` covers, plus its technologies."""
    technologies = ", ".join(technology.name for technology in fact.technologies)
    parts = (fact.title, fact.organization, fact.summary, fact.context, technologies)
    return "\n".join(part for part in parts if part)


def embed_pending(session: Session, embedder: Embedder) -> int:
    """Embed the facts and variants that are new or were edited. The caller commits.

    The import clears the embedding of whatever it edits, so a missing embedding is the only sign
    needed. Returns how many texts were embedded.
    """
    facts = session.scalars(
        select(models.Fact)
        .where(models.Fact.embedding.is_(None))
        .options(selectinload(models.Fact.technologies))
        .order_by(models.Fact.id)
    ).all()
    variants = session.scalars(
        select(models.FactVariant)
        .where(models.FactVariant.embedding.is_(None))
        .order_by(models.FactVariant.id)
    ).all()

    rows: list[models.Fact | models.FactVariant] = [*facts, *variants]
    if rows:
        texts = [*map(fact_document, facts), *(variant.text for variant in variants)]
        for row, vector in zip(rows, embedder.embed_documents(texts), strict=True):
            row.embedding = vector
        session.flush()
    return len(rows)
