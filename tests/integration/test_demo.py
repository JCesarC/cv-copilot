"""The demo: the seed of the fictional profile, and the links to its CVs."""

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from conftest import SameEmbedder
from fake_model import FakeModel
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from test_mcp import POSTING

from copilot.db import models
from copilot.demo.profiles import DemoProfile
from copilot.demo.seed import SeedRefused, seed
from copilot.domain import FactKind, FactSource, Language
from copilot.mcp import tools
from copilot.mcp.tools import Copilot
from copilot.pipeline.analysis import AnalysisResult
from evals.posting_analysis import load_cases

pytestmark = pytest.mark.integration

NOW = datetime(2026, 1, 15, tzinfo=UTC)


def _waiting(session: Session) -> int:
    return sum(
        session.scalars(
            select(func.count()).select_from(table).where(table.approved_at.is_(None))
        ).one()
        for table in (models.FactVariant, models.RoleText)
    )


def test_the_seed_leaves_every_text_approved_and_can_run_again(cli_database: Engine) -> None:
    for _ in range(2):
        with Session(cli_database) as session:
            seed(session, now=NOW)
            session.commit()

    with Session(cli_database) as session:
        assert session.scalars(select(models.Profile.full_name)).all() == ["Ada Example"]
        assert session.scalars(select(func.count()).select_from(models.FactVariant)).one() > 0
        assert _waiting(session) == 0


def test_the_seed_loads_the_named_profile(cli_database: Engine) -> None:
    with Session(cli_database) as session:
        seed(session, now=NOW, profile=DemoProfile.SENIOR_BACKEND)
        session.commit()

    with Session(cli_database) as session:
        assert session.scalars(select(models.Profile.full_name)).all() == ["Ada Example"]


def test_the_seed_loads_the_junior_profile(cli_database: Engine) -> None:
    with Session(cli_database) as session:
        seed(session, now=NOW, profile=DemoProfile.JUNIOR_FULL_STACK)
        session.commit()

    with Session(cli_database) as session:
        assert session.scalars(select(models.Profile.full_name)).all() == ["Sam Example"]
        assert _waiting(session) == 0


def test_the_seed_loads_the_ai_profile(cli_database: Engine) -> None:
    with Session(cli_database) as session:
        seed(session, now=NOW, profile=DemoProfile.AI_ENGINEER)
        session.commit()

    with Session(cli_database) as session:
        assert session.scalars(select(models.Profile.full_name)).all() == ["Noor Example"]
        assert _waiting(session) == 0


def test_the_seed_refuses_the_junior_profile_over_the_senior_one(cli_database: Engine) -> None:
    with Session(cli_database) as session:
        seed(session, now=NOW, profile=DemoProfile.SENIOR_BACKEND)
        session.commit()

    with Session(cli_database) as session:
        before = session.scalar(select(func.count()).select_from(models.Fact))
        with pytest.raises(SeedRefused):
            seed(session, now=NOW, profile=DemoProfile.JUNIOR_FULL_STACK)

    with Session(cli_database) as session:
        assert session.scalars(select(models.Profile.full_name)).all() == ["Ada Example"]
        assert session.scalar(select(func.count()).select_from(models.Fact)) == before


def test_the_demo_starts_again_after_a_credential_is_proposed(
    cli_database: Engine, tmp_path: Path
) -> None:
    with Session(cli_database) as session:
        seed(session, now=NOW)
        session.commit()
    client = FakeModel(support={}).server().client()
    copilot = Copilot(cli_database, client=lambda: client, embedder=SameEmbedder(), output=tmp_path)
    proposal = copilot.add_credential(
        FactKind.COURSE,
        title="Distributed Systems",
        organization="Example School",
        language=Language.EN,
        completed_on="2025",
        expires_on=None,
        in_progress=False,
        summary=None,
        technologies=[],
        evidence=None,
    )

    with Session(cli_database) as session:
        seed(session, now=NOW)
        session.commit()

        assert session.get_one(models.Fact, proposal.fact_id).verified_at is None


def test_the_seed_refuses_a_database_with_other_facts(cli_database: Engine) -> None:
    with Session(cli_database) as session:
        session.add(
            models.Fact(
                id=uuid4(),
                kind=FactKind.SPOKEN_LANGUAGE,
                language=Language.EN,
                title="Portuguese",
                summary="Speaks Portuguese",
                source=FactSource.IMPORT,
                verified_at=NOW,
            )
        )
        session.commit()

    with Session(cli_database) as session:
        with pytest.raises(SeedRefused):
            seed(session, now=NOW)

        assert session.scalars(select(models.Profile)).all() == []


def test_a_demo_cv_is_returned_as_links(
    approved_profile: Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    case = next(case for case in load_cases() if case.posting == "backend-engineer.md")
    monkeypatch.setattr(
        tools, "analyze_posting", lambda client, text: AnalysisResult(case.expected, ())
    )
    client = FakeModel(support={}).server().client()
    published: list[Path] = []

    def publish(path: Path) -> str:
        published.append(path)
        return f"https://files.example/{path.name}?X-Amz-Signature=15550100"

    copilot = Copilot(
        approved_profile,
        client=lambda: client,
        embedder=SameEmbedder(),
        output=tmp_path,
        publish=publish,
    )
    posting = copilot.analyze_posting(POSTING)

    answer = copilot.generate_cv(posting.posting_id, Language.EN, None)

    assert answer.cv is not None
    assert [path.suffix for path in published] == [".pdf", ".md"]
    assert answer.cv.pdf == f"https://files.example/{published[0].name}?X-Amz-Signature=15550100"
    assert answer.cv.markdown.endswith(".md?X-Amz-Signature=15550100")
