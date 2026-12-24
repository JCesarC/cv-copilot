from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from copilot import domain
from copilot.db import models
from copilot.domain import (
    Angle,
    CVStatus,
    DatePrecision,
    Evidence,
    EvidenceKind,
    FactKind,
    FactSource,
    Language,
    LineRule,
    LineStatus,
    Metric,
    MetricKind,
    PostingSource,
    ProfileLink,
    Rejection,
)

pytestmark = pytest.mark.integration

NOW = datetime(2026, 1, 15, tzinfo=UTC)

WORK: dict[str, Any] = {
    "kind": FactKind.ACHIEVEMENT,
    "language": Language.EN,
    "organization": "Acme Robotics",
    "title": "Backend Engineer",
    "start_date": date(2022, 3, 1),
    "end_date": date(2024, 6, 1),
    "date_precision": DatePrecision.MONTH,
    "summary": "Reduced the latency of the orders API",
}
PROJECT: dict[str, Any] = {
    "kind": FactKind.PROJECT,
    "language": Language.EN,
    "title": "Trail Alerts",
    "start_date": date(2022, 1, 1),
    "date_precision": DatePrecision.YEAR,
    "summary": "Built a service that sends storm alerts",
}
CERTIFICATION: dict[str, Any] = {
    "kind": FactKind.CERTIFICATION,
    "language": Language.EN,
    "organization": "Example Cloud",
    "title": "Example Cloud Practitioner",
    "end_date": date(2023, 1, 1),
    "date_precision": DatePrecision.YEAR,
    "summary": "Example Cloud Practitioner certification",
}
SPOKEN_LANGUAGE: dict[str, Any] = {
    "kind": FactKind.SPOKEN_LANGUAGE,
    "language": Language.EN,
    "title": "Spanish",
    "summary": "Native speaker",
}


def stored_fact(**values: Any) -> models.Fact:
    return models.Fact(source=FactSource.IMPORT, **values)


def test_fact_survives_a_round_trip_to_the_shared_type(session: Session) -> None:
    metric = Metric(kind=MetricKind.PERCENTAGE, value=Decimal("99.90"), label="availability")
    evidence = Evidence(kind=EvidenceKind.REPOSITORY, reference="https://example.com/orders")
    row = stored_fact(
        **WORK,
        metrics=(metric,),
        evidence=(evidence,),
        technologies=[models.Technology(name="PostgreSQL", aliases=["Postgres"])],
        variants=[models.FactVariant(language=Language.ES, angle=Angle.ANY, text="Reduje…")],
    )
    session.add(row)
    session.flush()
    session.expire_all()

    fact = domain.Fact.model_validate(row)
    variant = domain.FactVariant.model_validate(row.variants[0])

    assert fact.metrics == (metric,)
    assert str(fact.metrics[0].value) == "99.90"
    assert fact.evidence == (evidence,)
    assert fact.technologies == (domain.Technology(name="PostgreSQL", aliases=("Postgres",)),)
    assert fact.date_precision is DatePrecision.MONTH
    assert fact.verified_at is None
    assert variant.fact_id == fact.id
    assert variant.approved_at is None


@pytest.mark.parametrize(
    "values", [WORK, PROJECT, CERTIFICATION, SPOKEN_LANGUAGE], ids=lambda v: v["kind"]
)
def test_valid_fact_is_accepted_by_the_type_and_by_the_database(
    session: Session, values: dict[str, Any]
) -> None:
    domain.FactInput(**values)
    session.add(stored_fact(**values))
    session.flush()


@pytest.mark.parametrize(
    ("base", "changes", "constraint"),
    [
        (WORK, {"date_precision": None}, "precision_with_dates"),
        (SPOKEN_LANGUAGE, {"date_precision": DatePrecision.YEAR}, "precision_with_dates"),
        (WORK, {"end_date": date(2024, 6, 30)}, "unknown_day_is_first"),
        (CERTIFICATION, {"end_date": date(2023, 5, 1)}, "unknown_month_is_january"),
        (WORK, {"end_date": date(2021, 1, 1)}, "end_after_start"),
        (CERTIFICATION, {"expires_on": date(2022, 1, 1)}, "expires_after_issue"),
        (WORK, {"start_date": None}, "work_has_start"),
        (PROJECT, {"start_date": None, "date_precision": None}, "project_has_start"),
        (PROJECT, {"title": None}, "credential_has_title"),
        (CERTIFICATION, {"title": None}, "credential_has_title"),
        (CERTIFICATION, {"end_date": None, "date_precision": None}, "certification_has_issue_date"),
        (WORK, {"expires_on": date(2025, 1, 1)}, "only_certifications_expire"),
        (SPOKEN_LANGUAGE, {"organization": "Acme Robotics"}, "spoken_language_is_bare"),
    ],
    ids=lambda value: value if isinstance(value, str) else "",
)
def test_invalid_fact_is_rejected_by_the_type_and_by_the_database(
    session: Session, base: dict[str, Any], changes: dict[str, Any], constraint: str
) -> None:
    values = base | changes

    with pytest.raises(ValidationError):
        domain.FactInput(**values)

    session.add(stored_fact(**values))
    with pytest.raises(IntegrityError, match=f"ck_facts_{constraint}"):
        session.flush()


@pytest.mark.parametrize(
    ("language", "summary", "query"),
    [
        (Language.EN, "Deployed services to the cloud", "deploying"),
        (Language.ES, "Desplegué servicios en la nube", "servicio"),
    ],
)
def test_full_text_search_uses_the_language_of_the_fact(
    session: Session, language: Language, summary: str, query: str
) -> None:
    session.add(stored_fact(**(WORK | {"language": language, "summary": summary})))
    session.flush()
    configuration = {Language.EN: "english", Language.ES: "spanish"}[language]

    matches = session.scalar(
        select(models.Fact.tsv.bool_op("@@")(func.to_tsquery(text(f"'{configuration}'"), query)))
    )

    assert matches is True


def test_embedding_supports_cosine_distance(session: Session) -> None:
    near, far = [1.0] + [0.0] * 1023, [0.0] * 1023 + [1.0]
    session.add_all(
        [
            stored_fact(**(WORK | {"summary": "far"}), embedding=far),
            stored_fact(**(WORK | {"summary": "near"}), embedding=near),
        ]
    )
    session.flush()

    distance = models.Fact.embedding.cosine_distance(near)

    assert session.scalars(select(models.Fact.summary).order_by(distance)).all() == ["near", "far"]


def test_profile_holds_a_single_row(session: Session) -> None:
    link = ProfileLink.model_validate({"label": "GitHub", "url": "https://example.com/ada"})
    session.add(models.Profile(full_name="Ada Example", email="ada@example.com", links=(link,)))
    session.flush()
    session.expire_all()
    assert session.scalars(select(models.Profile)).one().links == (link,)

    session.add(models.Profile(id=2, full_name="Other", email="other@example.com"))
    with pytest.raises(IntegrityError, match="ck_profile_single_row"):
        session.flush()


def test_profile_row_becomes_the_contact_of_a_cv(session: Session) -> None:
    link = ProfileLink.model_validate({"label": "GitHub", "url": "https://example.com/ada"})
    row = models.Profile(full_name="Ada Example", email="ada@example.com", links=(link,))
    session.add(row)
    session.flush()
    session.expire_all()

    contact = domain.Contact.model_validate(row)

    assert contact == domain.Contact(
        full_name="Ada Example", email="ada@example.com", links=(link,)
    )


def base_cv(language: Language, digest: str, *, is_active: bool) -> models.BaseCV:
    return models.BaseCV(
        language=language, markdown="# CV", source_sha256=digest * 64, is_active=is_active
    )


def test_each_language_has_at_most_one_active_base_cv(session: Session) -> None:
    session.add_all(
        [
            base_cv(Language.EN, "a", is_active=True),
            base_cv(Language.EN, "b", is_active=False),
            base_cv(Language.EN, "c", is_active=False),
            base_cv(Language.ES, "a", is_active=True),
        ]
    )
    session.flush()

    session.add(base_cv(Language.EN, "d", is_active=True))
    with pytest.raises(IntegrityError, match="uq_base_cvs_active_language"):
        session.flush()


def test_technology_names_are_unique_ignoring_case(session: Session) -> None:
    session.add_all([models.Technology(name="PostgreSQL"), models.Technology(name="postgresql")])
    with pytest.raises(IntegrityError, match="uq_technologies_lower_name"):
        session.flush()


@pytest.fixture
def draft(session: Session) -> models.CVVersion:
    posting = models.Posting(source=PostingSource.PASTED, raw_text="We need a backend engineer")
    session.add(posting)
    session.flush()
    version = models.CVVersion(
        posting_id=posting.id,
        template="backend",
        language=Language.EN,
        markdown="# CV",
        status=CVStatus.DRAFT,
    )
    session.add(version)
    session.flush()
    return version


def test_cv_version_cannot_leave_draft_without_an_approval_date(
    session: Session, draft: models.CVVersion
) -> None:
    draft.status = CVStatus.APPROVED
    draft.approved_at = NOW
    session.flush()

    draft.approved_at = None
    with pytest.raises(IntegrityError, match="ck_cv_versions_approval_recorded"):
        session.flush()


REJECTION = Rejection(rule=LineRule.NUMBERS, reason="45% is not in the cited facts")
ACCEPTED: dict[str, Any] = {
    "status": LineStatus.ACCEPTED,
    "position": 1,
    "fact_ids": [uuid4()],
    "attempts": 1,
}
DROPPED: dict[str, Any] = {
    "status": LineStatus.DROPPED,
    "fact_ids": [],
    "attempts": 3,
    "rejection": REJECTION,
}


def cv_line(draft: models.CVVersion, **values: Any) -> models.CVLine:
    return models.CVLine(cv_version_id=draft.id, section="Experience", text="A line", **values)


def test_accepted_and_dropped_lines_are_stored(session: Session, draft: models.CVVersion) -> None:
    dropped = cv_line(draft, **DROPPED)
    session.add_all([cv_line(draft, **ACCEPTED), dropped])
    session.flush()
    session.expire_all()

    assert dropped.rejection == REJECTION


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        (ACCEPTED | {"fact_ids": []}, "accepted_is_grounded"),
        (ACCEPTED | {"position": None}, "accepted_is_grounded"),
        (ACCEPTED | {"rejection": REJECTION}, "accepted_is_grounded"),
        (DROPPED | {"rejection": None}, "dropped_is_explained"),
        (DROPPED | {"position": 1}, "dropped_is_explained"),
        (ACCEPTED | {"attempts": 4}, "attempts_range"),
    ],
)
def test_inconsistent_line_is_rejected(
    session: Session, draft: models.CVVersion, values: dict[str, Any], constraint: str
) -> None:
    session.add(cv_line(draft, **values))
    with pytest.raises(IntegrityError, match=f"ck_cv_lines_{constraint}"):
        session.flush()
