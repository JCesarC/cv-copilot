"""Search with the real model, over the fictional profile and requirements of its postings.

It downloads 1.1 GB the first time, so it only runs on request:

    COPILOT_MODEL_TESTS=1 uv run --env-file .env pytest -m model
"""

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.domain import PostingSource, RequirementKind
from copilot.facts.ingest import apply_import, plan_import
from copilot.facts.profile_file import load_profile_file
from copilot.retrieval import LocalEmbedder, RetrievedFact, retrieve_facts

pytestmark = [
    pytest.mark.integration,
    pytest.mark.model,
    pytest.mark.skipif(
        not os.environ.get("COPILOT_MODEL_TESTS"), reason="COPILOT_MODEL_TESTS is not set"
    ),
]

SAMPLE = Path(__file__).parents[2] / "data" / "sample" / "profile.toml"

# Requirement, and the keys of the facts that a person would pick for it. One of them is enough.
CASES = {
    "5 years or more of experience building backend services in Python.": {
        "acme-orders-latency",
        "acme-event-pipeline",
        "logistics-carrier-integrations",
    },
    "Strong SQL, and experience tuning PostgreSQL in production.": {"acme-orders-latency"},
    "Experience with message queues such as SQS or RabbitMQ.": {"acme-event-pipeline"},
    "Comfortable owning a service from design to on-call.": {"acme-on-call"},
    "Experience with AWS and Terraform.": {"logistics-ecs-migration"},
    "Production experience with Python.": {
        "acme-orders-latency",
        "acme-event-pipeline",
        "acme-support-search",
        "logistics-carrier-integrations",
    },
    "You have built retrieval-augmented generation: chunking, embeddings and hybrid search.": {
        "acme-support-search"
    },
    "You have designed evaluations for LLM features and used them to block regressions.": {
        "course-llm-applications"
    },
    "Experience with a vector database (pgvector, Qdrant or similar).": {"acme-support-search"},
    "Fluent English.": {"language-english"},
    "LangGraph or another agent framework.": {"course-llm-applications"},
    "Infrastructure as code with Terraform.": {"logistics-ecs-migration"},
    "Built CI/CD pipelines that other teams depend on.": {"logistics-ci"},
    "A cloud architecture certification.": {"cert-cloud-architect"},
    "Experience cutting cloud costs.": {"logistics-ecs-migration"},
    "Spanish, because half of the team works from Madrid.": {"language-spanish"},
    # Postings in Spanish have to find facts recorded in English.
    "Experiencia optimizando PostgreSQL en producción.": {"acme-orders-latency"},
    "Experiencia con colas de mensajes como SQS o RabbitMQ.": {"acme-event-pipeline"},
    "Experiencia con AWS y Terraform.": {"logistics-ecs-migration"},
    "Certificación en arquitectura de nube.": {"cert-cloud-architect"},
    "Inglés fluido.": {"language-english"},
    "Haber reducido costos de nube.": {"logistics-ecs-migration"},
    "Participar en guardias de servicios en producción.": {"acme-on-call"},
}


@pytest.fixture(scope="module")
def results(migrated_database: Engine) -> Iterator[dict[str, list[RetrievedFact]]]:
    with Session(migrated_database) as session:
        apply_import(
            session, plan_import(session, load_profile_file(SAMPLE)), now=datetime.now(UTC)
        )
        posting = models.Posting(source=PostingSource.PASTED, raw_text="Sample")
        session.add(posting)
        session.flush()
        requirements = [
            models.Requirement(posting_id=posting.id, kind=RequirementKind.MUST, text=text)
            for text in CASES
        ]
        session.add_all(requirements)
        session.flush()
        found = retrieve_facts(session, LocalEmbedder(), requirements, limit=3)
        yield {requirement.text: found[requirement.id] for requirement in requirements}
        session.rollback()


@pytest.mark.parametrize("text", CASES)
def test_a_right_fact_is_in_the_top_three(
    results: dict[str, list[RetrievedFact]], text: str
) -> None:
    keys = {entry.id: entry.key for entry in load_profile_file(SAMPLE).facts}

    assert CASES[text] & {keys[result.fact.id] for result in results[text][:3]}
