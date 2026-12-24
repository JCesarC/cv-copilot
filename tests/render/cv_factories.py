"""A fictional CV, in memory. It cites facts the way the pipeline will."""

from datetime import UTC, date, datetime
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from copilot.domain import (
    Angle,
    Contact,
    DatePrecision,
    DraftLine,
    Fact,
    FactKind,
    FactSource,
    FactVariant,
    Language,
    Section,
)

NOW = datetime(2026, 1, 15, tzinfo=UTC)

CONTACT = Contact.model_validate(
    {
        "full_name": "Ada Example",
        "email": "ada@example.com",
        "phone": "+1 555 0100",
        "location": "Springfield (remote)",
        "links": [
            {"label": "GitHub", "url": "https://example.com/ada/code"},
            {"label": "LinkedIn", "url": "https://example.com/ada/profile"},
        ],
    }
)


def fact(kind: FactKind = FactKind.ACHIEVEMENT, **values: Any) -> Fact:
    defaults: dict[str, Any] = {
        "id": uuid4(),
        "language": Language.EN,
        "summary": "A fact",
        "source": FactSource.IMPORT,
        "verified_at": NOW,
    }
    return Fact(kind=kind, **(defaults | values))


def line(section: Section | str, text: str, *facts: Fact, variants: Any = ()) -> DraftLine:
    return DraftLine(
        section=section,
        text=text,
        fact_ids=tuple(fact.id for fact in facts),
        variant_ids=tuple(variant.id for variant in variants),
    )


def variant(fact: Fact, text: str, **values: Any) -> FactVariant:
    defaults: dict[str, Any] = {
        "id": uuid4(),
        "language": Language.ES,
        "angle": Angle.ANY,
        "approved_at": NOW,
    }
    return FactVariant(fact_id=fact.id, text=text, **(defaults | values))


def stable_id(name: str) -> UUID:
    return uuid5(NAMESPACE_URL, name)


ACME: dict[str, Any] = {
    "organization": "Acme Robotics",
    "title": "Senior Backend Engineer",
    "start_date": date(2022, 3, 1),
    "date_precision": DatePrecision.MONTH,
}
LOGISTICS: dict[str, Any] = {
    "organization": "Example Logistics",
    "title": "Backend Developer",
    "start_date": date(2019, 6, 1),
    "end_date": date(2022, 2, 1),
    "date_precision": DatePrecision.MONTH,
}

LATENCY = fact(id=stable_id("latency"), **ACME)
PIPELINE = fact(id=stable_id("pipeline"), **ACME)
CARRIERS = fact(FactKind.RESPONSIBILITY, id=stable_id("carriers"), **LOGISTICS)
DEGREE = fact(
    FactKind.EDUCATION,
    id=stable_id("degree"),
    organization="Example State University",
    title="BSc in Computer Science",
    start_date=date(2015, 1, 1),
    end_date=date(2019, 1, 1),
    date_precision=DatePrecision.YEAR,
)
PROJECT = fact(
    FactKind.PROJECT,
    id=stable_id("project"),
    title="Trail Alerts",
    start_date=date(2016, 1, 1),
    end_date=date(2019, 1, 1),
    date_precision=DatePrecision.YEAR,
)
CERTIFICATE = fact(
    FactKind.CERTIFICATION,
    id=stable_id("certificate"),
    organization="Example Cloud Institute",
    title="Example Certified Cloud Architect",
    end_date=date(2024, 5, 1),
    expires_on=date(2027, 5, 1),
    date_precision=DatePrecision.MONTH,
)
ENGLISH = fact(FactKind.SPOKEN_LANGUAGE, id=stable_id("english"), title="English")
FACTS = (LATENCY, PIPELINE, CARRIERS, PROJECT, DEGREE, CERTIFICATE, ENGLISH)

# The older job goes first on purpose: the document has to sort the jobs.
LINES_EN = (
    line(
        Section.SUMMARY,
        "Backend engineer who builds and operates Python services on PostgreSQL.",
        LATENCY,
        CARRIERS,
    ),
    line(Section.SKILLS, "Python, FastAPI, Django, PostgreSQL, Amazon SQS", LATENCY, PIPELINE),
    line(
        Section.EXPERIENCE,
        "Maintained the REST integrations with 5 shipping carriers in Python and Django.",
        CARRIERS,
    ),
    line(
        Section.EXPERIENCE,
        "Cut the p95 latency of the orders API from 800 ms to 200 ms by rewriting its PostgreSQL "
        "queries and indexes.",
        LATENCY,
    ),
    line(
        Section.EXPERIENCE,
        "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day, with "
        "idempotent consumers and dead-letter queues for efficient, offline-safe workflows.",
        PIPELINE,
    ),
    line(Section.PROJECTS, "Built a web service that sends storm alerts.", PROJECT),
    line(Section.EDUCATION, "BSc in Computer Science, Example State University", DEGREE),
    line(
        Section.CREDENTIALS,
        "Example Certified Cloud Architect, Example Cloud Institute",
        CERTIFICATE,
    ),
    line(Section.LANGUAGES, "English: professional working proficiency", ENGLISH),
)

LATENCY_ES = variant(
    LATENCY,
    "Reduje la latencia p95 de la API de pedidos de 800 ms a 200 ms al reescribir sus consultas e "
    "índices de PostgreSQL.",
    id=stable_id("latency-es"),
    title="Ingeniera Backend Senior",
)
PIPELINE_ES = variant(
    PIPELINE,
    "Diseñé un flujo de eventos en Amazon SQS que procesa 400,000 mensajes al día.",
    id=stable_id("pipeline-es"),
)
VARIANTS_ES = (LATENCY_ES, PIPELINE_ES)
LINES_ES = (
    line(Section.EXPERIENCE, PIPELINE_ES.text, PIPELINE, variants=[PIPELINE_ES]),
    line(Section.EXPERIENCE, LATENCY_ES.text, LATENCY, variants=[LATENCY_ES]),
    line(Section.PROJECTS, "Construí un servicio web que envía alertas de tormenta.", PROJECT),
    line(
        Section.EDUCATION,
        "Licenciatura en Ciencias de la Computación, Example State University",
        DEGREE,
    ),
    line(
        Section.CREDENTIALS,
        "Example Certified Cloud Architect, Example Cloud Institute",
        CERTIFICATE,
    ),
)
