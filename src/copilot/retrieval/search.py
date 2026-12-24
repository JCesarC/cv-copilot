"""Hybrid search over the verified facts (docs/spec.md, section 5)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import ColumnElement, Float, Text, case, cast, func, literal, select
from sqlalchemy.dialects.postgresql import REGCONFIG, TSQUERY
from sqlalchemy.orm import Session, selectinload

from copilot.db import models
from copilot.domain import Fact, Language
from copilot.retrieval.embedding import Embedder
from copilot.retrieval.fusion import rrf_merge
from copilot.retrieval.index import embed_pending
from copilot.validation.names import find_names, technology_names


@dataclass(frozen=True)
class RetrievedFact:
    fact: Fact
    score: float
    """RRF score. It orders the facts of one search and says nothing about how good they are."""
    similarity: float
    """Cosine similarity of the closest text of the fact."""
    matches_text: bool
    """Whether the fact shares at least one word with the query."""


def retrieve_facts(
    session: Session, embedder: Embedder, requirements: Sequence[models.Requirement], *, limit: int
) -> dict[UUID, list[RetrievedFact]]:
    """Find the facts that may support each requirement, best first. The caller commits.

    Missing embeddings are computed first, so a fact that was just imported or edited is found.
    """
    embed_pending(session, embedder)
    pending = [requirement for requirement in requirements if requirement.embedding is None]
    if pending:
        vectors = embedder.embed_queries([requirement.text for requirement in pending])
        for requirement, vector in zip(pending, vectors, strict=True):
            requirement.embedding = vector
        session.flush()

    found = {}
    for requirement in requirements:
        assert requirement.embedding is not None
        found[requirement.id] = search_facts(
            session, requirement.text, requirement.embedding, limit=limit
        )
    return found


def search_facts(
    session: Session, text: str, embedding: Sequence[float], *, limit: int
) -> list[RetrievedFact]:
    """Rank the verified facts by words and by meaning, and merge both rankings.

    The result has the first `limit` facts, and after them every other one that used a technology
    that the text names. Many facts can share a technology, and the ranking cannot tell which of
    them is the best evidence.

    There is always a nearest fact, even for a requirement that nothing supports. Whoever calls this
    has to decide whether the facts found are enough.
    """
    text_rank = func.ts_rank(_document(), _query(text), type_=Float).label("text_rank")
    distance = _distance(embedding).label("distance")
    rows = session.execute(
        select(models.Fact.id, text_rank, distance).where(
            models.Fact.verified_at.is_not(None), models.Fact.embedding.is_not(None)
        )
    ).all()

    by_meaning = sorted(rows, key=lambda row: (row.distance, row.id))
    # ts_rank ties often. The distance breaks the tie, so that the ID does not act as a signal.
    by_words = sorted(
        (row for row in rows if row.text_rank > 0),
        key=lambda row: (-row.text_rank, row.distance, row.id),
    )
    merged = rrf_merge([[row.id for row in by_words], [row.id for row in by_meaning]])

    facts = {
        fact.id: Fact.model_validate(fact)
        for fact in session.scalars(
            select(models.Fact)
            .where(models.Fact.id.in_([id for id, _ in merged]))
            .options(selectinload(models.Fact.technologies))
        )
    }
    found = {row.id: row for row in rows}
    return [
        RetrievedFact(
            fact=facts[id],
            score=score,
            similarity=1 - found[id].distance,
            matches_text=found[id].text_rank > 0,
        )
        for position, (id, score) in enumerate(merged)
        if position < limit or find_names(text, technology_names(facts[id].technologies))
    ]


def _by_language(english: ColumnElement[str], spanish: ColumnElement[str]) -> ColumnElement[str]:
    return case((models.Fact.language == Language.ES, spanish), else_=english)


def _document() -> ColumnElement[str]:
    """The words of a fact, with the names and aliases of its technologies.

    `facts.tsv` cannot include them, because a generated column only reads its own table.
    """
    config = _by_language(cast("english", REGCONFIG), cast("spanish", REGCONFIG))
    technologies = (
        select(
            func.string_agg(
                func.concat_ws(
                    " ",
                    models.Technology.name,
                    func.array_to_string(models.Technology.aliases, " "),
                ),
                " ",
            )
        )
        .join(models.fact_technologies)
        .where(models.fact_technologies.c.fact_id == models.Fact.id)
        .correlate(models.Fact)
        .scalar_subquery()
    )
    return models.Fact.tsv.op("||")(func.to_tsvector(config, func.coalesce(technologies, "")))


def _query(text: str) -> ColumnElement[str]:
    """Any word of the text, stemmed in the language of each fact.

    A requirement is a sentence, and no fact has all of its words, so the "and" that PostgreSQL puts
    between them becomes an "or".
    """
    # The 5 of "5 years of experience" is not the 5 of "5 carriers". S3 and EC2 are not affected.
    words = re.sub(r"(?<![\w.-])\d[\d.,]*(?![\w-])", " ", text)
    # PostgreSQL reads "Python/Django" as one word, a path. Add its parts and keep it for "CI/CD".
    words = f"{words} {words.replace('/', ' ')}"

    def any_word(config: str) -> ColumnElement[str]:
        all_words = cast(func.plainto_tsquery(cast(config, REGCONFIG), words), Text)
        return cast(func.replace(all_words, "&", "|"), TSQUERY)

    return _by_language(any_word("english"), any_word("spanish"))


def _distance(embedding: Sequence[float]) -> ColumnElement[float]:
    """Cosine distance to the fact or to its closest approved variant."""
    vector = literal(list(embedding), models.Fact.embedding.type)
    closest_variant = (
        select(func.min(func.cosine_distance(models.FactVariant.embedding, vector)))
        .where(
            models.FactVariant.fact_id == models.Fact.id,
            models.FactVariant.approved_at.is_not(None),
        )
        .correlate(models.Fact)
        .scalar_subquery()
    )
    return func.least(
        func.cosine_distance(models.Fact.embedding, vector), closest_variant, type_=Float
    )
