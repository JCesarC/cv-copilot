from collections.abc import Sequence
from datetime import UTC, date, datetime
from math import cos, sin
from typing import Any

import pytest
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.db.models import EMBEDDING_DIMENSIONS
from copilot.domain import (
    Angle,
    DatePrecision,
    FactKind,
    FactSource,
    Language,
    PostingSource,
    RequirementKind,
)
from copilot.retrieval import retrieve_facts, search_facts
from copilot.retrieval.index import embed_pending, fact_document

pytestmark = pytest.mark.integration

NOW = datetime(2026, 1, 15, tzinfo=UTC)


def direction(angle: float) -> list[float]:
    """A unit vector. The distance to `direction(0)` grows with the angle, up to pi."""
    return [cos(angle), sin(angle), *[0.0] * (EMBEDDING_DIMENSIONS - 2)]


QUERY = direction(0)


def add_fact(
    session: Session,
    summary: str,
    *,
    angle: float | None = 1.5,
    verified: bool = True,
    technologies: Sequence[models.Technology] = (),
    **fields: Any,
) -> models.Fact:
    values: dict[str, Any] = {
        "kind": FactKind.ACHIEVEMENT,
        "language": Language.EN,
        "start_date": date(2022, 1, 1),
        "date_precision": DatePrecision.YEAR,
        "source": FactSource.IMPORT,
        "metrics": (),
        "evidence": (),
        "verified_at": NOW if verified else None,
        "embedding": None if angle is None else direction(angle),
        "technologies": list(technologies),
    }
    fact = models.Fact(summary=summary, **(values | fields))
    session.add(fact)
    session.flush()
    return fact


def add_variant(
    session: Session, fact: models.Fact, angle: float | None, *, approved: bool
) -> models.FactVariant:
    variant = models.FactVariant(
        fact_id=fact.id,
        language=Language.EN,
        angle=Angle.ANY,
        text="A variant",
        approved_at=NOW if approved else None,
        embedding=None if angle is None else direction(angle),
    )
    session.add(variant)
    session.flush()
    return variant


def add_requirements(session: Session, *texts: str) -> list[models.Requirement]:
    posting = models.Posting(source=PostingSource.PASTED, raw_text="A posting")
    session.add(posting)
    session.flush()
    requirements = [
        models.Requirement(posting_id=posting.id, kind=RequirementKind.MUST, text=text)
        for text in texts
    ]
    session.add_all(requirements)
    session.flush()
    return requirements


def found(session: Session, text: str) -> list[str]:
    return [result.fact.summary for result in search_facts(session, text, QUERY, limit=10)]


def matched_by_words(session: Session, text: str) -> list[str]:
    results = search_facts(session, text, QUERY, limit=10)
    return [result.fact.summary for result in results if result.matches_text]


def test_words_and_meaning_together_beat_either_one(session: Session) -> None:
    add_fact(session, "Closest in meaning", angle=0.1)
    add_fact(session, "Tuned the database indexes", angle=0.2)
    add_fact(session, "Unrelated", angle=1.0)

    first, second, third = search_facts(session, "Tuning a database", QUERY, limit=10)

    assert first.fact.summary == "Tuned the database indexes"
    assert first.matches_text
    assert first.score == pytest.approx(1 / 61 + 1 / 62)
    assert first.similarity == pytest.approx(cos(0.2))
    assert (second.fact.summary, second.matches_text) == ("Closest in meaning", False)
    assert third.fact.summary == "Unrelated"


def test_limit_keeps_the_best(session: Session) -> None:
    for angle in (0.3, 0.1, 0.2):
        add_fact(session, f"Fact at {angle}", angle=angle)

    results = search_facts(session, "Rust", QUERY, limit=2)

    assert [result.fact.summary for result in results] == ["Fact at 0.1", "Fact at 0.2"]


def test_the_limit_does_not_hide_facts_with_a_technology_that_the_text_names(
    session: Session,
) -> None:
    react = models.Technology(name="React", aliases=["React.js"])
    add_fact(session, "React at a course", angle=0.1, technologies=[react])
    add_fact(session, "Close, about something else", angle=0.2)
    add_fact(session, "Built the checkout", angle=1.2, technologies=[react])
    add_fact(session, "Wrote the reports", angle=1.3)
    add_fact(session, "Unverified", angle=1.4, technologies=[react], verified=False)

    results = search_facts(session, "Experience with React.js", QUERY, limit=1)

    assert [result.fact.summary for result in results] == [
        "React at a course",
        "Built the checkout",
    ]


def test_unverified_facts_are_never_found(session: Session) -> None:
    add_fact(session, "Wrote Rust services", angle=0, verified=False)

    assert found(session, "Rust services") == []


def test_technologies_are_found_by_name_and_by_alias(session: Session) -> None:
    aws = models.Technology(name="Amazon Web Services", aliases=["AWS"])
    terraform = models.Technology(name="Terraform")
    add_fact(session, "Moved the services", technologies=[aws, terraform])
    add_fact(session, "Wrote the reports")

    assert matched_by_words(session, "Experience with AWS") == ["Moved the services"]
    assert matched_by_words(session, "Terraform") == ["Moved the services"]


def test_words_joined_by_a_slash_are_found_apart_and_together(session: Session) -> None:
    add_fact(session, "Built services", technologies=[models.Technology(name="Python")])
    add_fact(session, "Maintained the CI/CD setup")

    assert matched_by_words(session, "Python/Django") == ["Built services"]
    assert matched_by_words(session, "CI/CD") == ["Maintained the CI/CD setup"]


def test_years_of_experience_do_not_match_other_numbers(session: Session) -> None:
    add_fact(session, "Integrated 5 carriers")
    add_fact(session, "Stored files", technologies=[models.Technology(name="S3")])

    assert matched_by_words(session, "5+ years of Rust") == []
    assert matched_by_words(session, "S3") == ["Stored files"]


def test_each_fact_is_read_in_its_own_language(session: Session) -> None:
    add_fact(session, "Migré los servidores a contenedores", language=Language.ES)
    add_fact(session, "Migrated the servers to containers")

    assert matched_by_words(session, "migrar un servidor") == [
        "Migré los servidores a contenedores"
    ]
    assert matched_by_words(session, "migrating a server") == ["Migrated the servers to containers"]


@pytest.mark.parametrize("text", ["", "the of and", "'; & | ! :* <-> (", "a?b&c http://x.com/?a&b"])
def test_text_without_useful_words_falls_back_to_meaning(session: Session, text: str) -> None:
    add_fact(session, "Far", angle=1.0)
    add_fact(session, "Near", angle=0.1)

    assert found(session, text) == ["Near", "Far"]


def test_only_approved_variants_bring_a_fact_closer(session: Session) -> None:
    approved = add_fact(session, "With an approved variant", angle=1.0)
    add_variant(session, approved, 0.3, approved=True)
    unapproved = add_fact(session, "With an unapproved variant", angle=0.9)
    add_variant(session, unapproved, 0.1, approved=False)

    first, second = search_facts(session, "Rust", QUERY, limit=10)

    assert first.fact.summary == "With an approved variant"
    assert first.similarity == pytest.approx(cos(0.3))
    assert second.fact.summary == "With an unapproved variant"
    assert second.similarity == pytest.approx(cos(0.9))


def test_tied_words_are_ordered_by_meaning(session: Session) -> None:
    # The second word list would otherwise be ordered by ID, which says nothing about the fact.
    for angle in (0.5, 0.2, 0.4, 0.1, 0.3):
        add_fact(session, "Wrote Rust services", title=f"At {angle}", angle=angle)

    results = search_facts(session, "Rust", QUERY, limit=10)

    assert [r.fact.title for r in results] == ["At 0.1", "At 0.2", "At 0.3", "At 0.4", "At 0.5"]


class RecordingEmbedder:
    def __init__(self) -> None:
        self.documents: list[str] = []
        self.queries: list[str] = []

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        self.documents += texts
        return [direction(0.5) for _ in texts]

    def embed_queries(self, texts: Sequence[str]) -> list[list[float]]:
        self.queries += texts
        return [QUERY for _ in texts]


def test_document_of_a_fact_has_its_technologies(session: Session) -> None:
    fact = add_fact(
        session,
        "Reduced the latency",
        title="Engineer",
        organization="Acme",
        technologies=[models.Technology(name="Python"), models.Technology(name="PostgreSQL")],
    )
    session.refresh(fact)

    assert fact_document(fact) == "Engineer\nAcme\nReduced the latency\nPostgreSQL, Python"


def test_only_missing_embeddings_are_computed(session: Session) -> None:
    done = add_fact(session, "Already embedded", angle=0.1)
    add_variant(session, done, None, approved=False)
    add_fact(session, "New", angle=None)
    embedder = RecordingEmbedder()

    assert embed_pending(session, embedder) == 2
    assert embedder.documents == ["New", "A variant"]
    assert embed_pending(session, embedder) == 0


def test_new_facts_are_found_without_a_separate_step(session: Session) -> None:
    add_fact(session, "Wrote Rust services", angle=None)
    requirements = add_requirements(session, "Rust", "Go")
    embedder = RecordingEmbedder()

    results = retrieve_facts(session, embedder, requirements, limit=5)
    again = retrieve_facts(session, embedder, requirements, limit=5)

    assert [r.fact.summary for r in results[requirements[0].id]] == ["Wrote Rust services"]
    assert results[requirements[0].id][0].matches_text
    assert not results[requirements[1].id][0].matches_text
    assert again == results
    assert embedder.queries == ["Rust", "Go"]
    assert embedder.documents == ["Wrote Rust services"]
