"""The MCP server through a real client, with prepared answers instead of the models."""

import json
from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from typing import Any
from uuid import uuid4

import anyio
import pytest
from conftest import TUNING, SameEmbedder
from fake_model import FakeModel
from mcp import Client
from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.domain import CVStatus
from copilot.mcp import tools
from copilot.mcp.server import build_server
from copilot.mcp.tools import Copilot
from copilot.pipeline import job_boards
from copilot.pipeline.analysis import AnalysisResult
from copilot.pipeline.generation import generate_cv
from copilot.pipeline.job_boards import FetchedPosting, PostingLink
from evals.posting_analysis import POSTINGS, load_cases

pytestmark = pytest.mark.integration

POSTING = (POSTINGS / "backend-engineer.md").read_text(encoding="utf-8")
PRIVATE = ("Ada Example", "ada@example.com", "555 0100", "Springfield")


@pytest.fixture
def analyzed(monkeypatch: pytest.MonkeyPatch) -> None:
    case = next(case for case in load_cases() if case.posting == "backend-engineer.md")
    monkeypatch.setattr(
        tools, "analyze_posting", lambda client, text: AnalysisResult(case.expected, ())
    )


@pytest.fixture
def model() -> FakeModel:
    return FakeModel(support={TUNING: ("Reduced the p95 latency",)})


@pytest.fixture
def copilot(approved_profile: Engine, model: FakeModel, analyzed: None, tmp_path: Path) -> Copilot:
    client = model.server().client()
    return Copilot(
        approved_profile, client=lambda: client, embedder=SameEmbedder(), output=tmp_path
    )


class Caller:
    """Calls tools as an MCP client does, and keeps everything that the server sent back."""

    def __init__(self, copilot: Copilot) -> None:
        self.server = build_server(copilot)
        self.received: list[str] = []

    def __call__(self, tool: str, **arguments: Any) -> Any:
        async def call() -> Any:
            async with Client(self.server) as client:
                return await client.call_tool(tool, arguments)

        result = anyio.run(call)
        text = "\n".join(block.text for block in result.content if block.type == "text")
        self.received.append(text + json.dumps(result.structured_content))
        assert not result.is_error, text
        return result.structured_content

    def fails(self, tool: str, **arguments: Any) -> str:
        with pytest.raises(AssertionError) as failure:
            self(tool, **arguments)
        return str(failure.value)


def evidence_references(engine: Engine) -> list[str]:
    with Session(engine) as session:
        return [
            item.reference
            for evidence in session.scalars(select(models.Fact.evidence))
            for item in evidence
        ]


def test_there_is_no_tool_that_approves(copilot: Copilot) -> None:
    async def names() -> list[str]:
        async with Client(build_server(copilot)) as client:
            return [tool.name for tool in (await client.list_tools()).tools]

    assert sorted(anyio.run(names)) == [
        "add_credential",
        "analyze_posting",
        "coverage_report",
        "generate_cv",
        "list_applications",
        "record_application",
        "search_facts",
        "update_application",
        "validate_cv",
    ]


def test_a_posting_becomes_a_recorded_application(
    approved_profile: Engine, copilot: Copilot, model: FakeModel, tmp_path: Path
) -> None:
    call = Caller(copilot)

    assert call("search_facts", query="PostgreSQL latency")["facts"]
    posting = call("analyze_posting", text=POSTING)
    again = call("analyze_posting", text=POSTING)
    assert (again["posting_id"], again["already_analyzed"]) == (posting["posting_id"], True)

    report = call("coverage_report", posting_id=posting["posting_id"])
    assert report["covered"] == 1
    assert call("coverage_report", posting_id=posting["posting_id"]) == report
    assert len(model.prompts("coverage")) == 1
    call("coverage_report", posting_id=posting["posting_id"], refresh=True)
    assert len(model.prompts("coverage")) == 2

    generated = call("generate_cv", posting_id=posting["posting_id"])
    assert generated["status"] == "ready"
    cv = generated["cv"]
    assert (cv["lines"][0]["section"], cv["headline_note"]) == ("headline", None)
    assert (tmp_path / f"{cv['cv_id']}.pdf").exists()
    assert f"copilot approve {cv['cv_id']}" in cv["next_step"]
    assert [line["position"] for line in cv["lines"]] == list(range(1, len(cv["lines"]) + 1))

    assert call("validate_cv", cv_id=cv["cv_id"])["passed"]
    experience = next(line for line in cv["lines"] if line["section"] == "experience")
    invented = call(
        "validate_cv",
        cv_id=cv["cv_id"],
        changes={experience["position"]: experience["text"] + " for 9999 users"},
    )
    assert not invented["passed"]
    assert any("9999" in problem for problem in invented["problems"])
    assert call("validate_cv", cv_id=cv["cv_id"])["passed"], "a trial changes nothing"

    error = call.fails("record_application", cv_id=cv["cv_id"], channel="email")
    assert "is not approved" in error
    with Session(approved_profile) as session:
        row = session.get_one(models.CVVersion, cv["cv_id"])
        row.status, row.approved_at = CVStatus.APPROVED, datetime.now(UTC)
        session.commit()
    application = call(
        "record_application",
        cv_id=cv["cv_id"],
        channel="email",
        notes="Reply to ada@example.com or +1 (555) 0100, Ada Example",
    )
    assert application["notes"] == "Reply to [hidden] or [hidden], [hidden]"
    updated = call(
        "update_application",
        application_id=application["application_id"],
        status="interviewing",
    )
    assert updated["application"]["status"] == "interviewing"
    listed = call("list_applications", statuses=["interviewing"])
    assert [item["cv_id"] for item in listed["applications"]] == [cv["cv_id"]]

    received = "\n".join(call.received)
    references = evidence_references(approved_profile)
    assert references
    for private in (*PRIVATE, *references):
        assert private not in received


def test_a_slow_cv_is_picked_up_by_calling_again(
    approved_profile: Engine,
    model: FakeModel,
    analyzed: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    release = Event()

    def slow(*args: Any, **kwargs: Any) -> Any:
        assert release.wait(timeout=30)
        return generate_cv(*args, **kwargs)

    monkeypatch.setattr(tools, "generate_cv", slow)
    client = model.server().client()
    copilot = Copilot(
        approved_profile,
        client=lambda: client,
        embedder=SameEmbedder(),
        output=tmp_path,
        wait_seconds=0.05,
    )
    call = Caller(copilot)
    posting_id = call("analyze_posting", text=POSTING)["posting_id"]

    assert call("generate_cv", posting_id=posting_id)["status"] == "running"
    assert call("generate_cv", posting_id=posting_id)["status"] == "running"
    release.set()
    copilot._wait_seconds = 30
    assert call("generate_cv", posting_id=posting_id)["status"] == "ready"

    with Session(approved_profile) as session:
        assert session.scalar(select(func.count()).select_from(models.CVVersion)) == 1


def test_errors_say_what_to_do(copilot: Copilot) -> None:
    call = Caller(copilot)

    assert "analyze_posting first" in call.fails("coverage_report", posting_id=str(uuid4()))
    assert "analyze_posting first" in call.fails("generate_cv", posting_id=str(uuid4()))
    assert "there is no CV" in call.fails("validate_cv", cv_id=str(uuid4()))
    assert "validation error" in call.fails("search_facts", query="x", limit=1000).lower()


def test_a_database_that_is_down_is_explained(model: FakeModel, tmp_path: Path) -> None:
    engine = create_engine("postgresql+psycopg://nobody:secret@127.0.0.1:1/nothing")
    client = model.server().client()
    copilot = Copilot(engine, client=lambda: client, embedder=SameEmbedder(), output=tmp_path)

    error = Caller(copilot).fails("list_applications")

    assert "docker compose up" in error
    assert "secret" not in error


def test_a_posting_can_be_given_by_its_link(
    copilot: Copilot, monkeypatch: pytest.MonkeyPatch
) -> None:
    link = "https://job-boards.greenhouse.io/initech/jobs/123"

    def fetch(named: PostingLink) -> FetchedPosting:
        return FetchedPosting(named.source, named.url, "Engineer", "Initech", None, POSTING.strip())

    monkeypatch.setattr(job_boards, "fetch_posting", fetch)
    call = Caller(copilot)

    by_link = call("analyze_posting", url=link)
    by_text = call("analyze_posting", text=POSTING)

    assert by_link["company"] == "Initech"
    assert by_text["posting_id"] == by_link["posting_id"]
    assert by_text["already_analyzed"]
    assert "one of the two" in call.fails("analyze_posting")
    assert "one of the two" in call.fails("analyze_posting", url=link, text=POSTING)
    assert "Paste the text" in call.fails("analyze_posting", url="https://initech.example/jobs/1")
