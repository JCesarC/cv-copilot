"""A course proposed over MCP, verified in the terminal (docs/spec.md, section 8)."""

import tomllib
from pathlib import Path
from typing import Any

import pytest
from fake_model import FakeModel
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from test_mcp import POSTING, Caller, analyzed, copilot, model
from typer.testing import CliRunner

from copilot import cli
from copilot.db import models
from copilot.domain import FactSource
from copilot.facts.technologies import load_known_technologies
from evals.sample import PROFILE

pytestmark = pytest.mark.integration

__all__ = ["analyzed", "copilot", "model"]

COURSE: dict[str, Any] = {
    "kind": "course",
    "title": "Terraform in Practice",
    "organization": "Example Academy",
    "completed_on": "2025-11",
    "technologies": ["Terraform", "Pulumi"],
    "evidence": "https://certificates.example.org/abc-123",
}
LINE = "Terraform in Practice, Example Academy"


def run(*arguments: str, answer: str = "y\n") -> str:
    result = CliRunner().invoke(cli.app, list(arguments), input=answer)
    return result.output


def stored(engine: Engine, fact_id: str) -> models.Fact | None:
    with Session(engine) as session:
        return session.get(models.Fact, fact_id)


def known(engine: Engine) -> set[str]:
    with Session(engine) as session:
        return {technology.name for technology in load_known_technologies(session)}


def generate(call: Caller) -> dict[str, Any]:
    posting = call("analyze_posting", text=POSTING)
    cv: dict[str, Any] = call("generate_cv", posting_id=posting["posting_id"])["cv"]
    return cv


def test_a_course_reaches_the_cv_only_after_it_is_verified(
    approved_profile: Engine, copilot: Any, model: FakeModel, tmp_path: Path
) -> None:
    call = Caller(copilot)

    proposal = call("add_credential", **COURSE)
    fact_id = proposal["fact_id"]
    assert (proposal["status"], proposal["cv_line"]) == ("unverified", LINE)
    assert proposal["completed_on"] == "2025-11"
    assert f"copilot verify-fact {fact_id}" in proposal["next_step"]
    assert "certificates.example.org" not in call.received[-1], "evidence stays on the machine"
    row = stored(approved_profile, fact_id)
    assert row is not None
    assert (row.source, row.verified_at) == (FactSource.MCP, None)

    assert LINE not in [line["text"] for line in generate(call)["lines"]]
    facts = call("search_facts", query="Terraform in Practice", limit=20)["facts"]
    assert fact_id not in [fact["id"] for fact in facts]
    assert "Pulumi" not in known(approved_profile)

    assert fact_id in run("verify-fact")
    assert "not verified" in run("verify-fact", fact_id, answer="n\n")
    assert stored(approved_profile, fact_id).verified_at is None  # type: ignore[union-attr]
    output = run("verify-fact", fact_id)
    assert "https://certificates.example.org/abc-123" in output
    assert "Verified." in output

    assert LINE in [line["text"] for line in generate(call)["lines"]]
    assert "Pulumi" in known(approved_profile)
    assert "already verified" in run("verify-fact", fact_id)
    assert "already a verified fact" in call.fails("add_credential", **COURSE)


def test_the_entry_for_the_profile_file_is_the_same_fact(
    approved_profile: Engine, copilot: Any, tmp_path: Path
) -> None:
    proposal = Caller(copilot)(
        "add_credential",
        kind="certification",
        title='Docker "Deep Dive" 2',
        organization="Instituto Ñandú",
        completed_on="2025",
        expires_on="2028",
        summary="Images, networking and volumes",
        technologies=["docker"],
        evidence="Certificate D-2",
    )
    output = run("verify-fact", proposal["fact_id"])
    entry = output[output.index("[[facts]]") :]
    assert tomllib.loads(entry)["facts"][0]["key"] == "docker-deep-dive-2-instituto-nandu"

    path = tmp_path / "more.toml"
    path.write_text(entry, encoding="utf-8")
    again = run("ingest-facts", str(path))
    assert "1 facts already imported, without changes" in again
    assert "approval" not in again


def test_the_same_proposal_twice_is_stored_once(approved_profile: Engine, copilot: Any) -> None:
    call = Caller(copilot)
    first = call("add_credential", **COURSE)
    second = call("add_credential", **COURSE)
    assert (second["fact_id"], second["already_proposed"]) == (first["fact_id"], True)

    changed = {**COURSE, "completed_on": "2025-10"}
    assert "--discard" in call.fails("add_credential", **changed)
    assert "kept" in run("verify-fact", first["fact_id"], "--discard", answer="n\n")
    assert "Deleted." in run("verify-fact", first["fact_id"], "--discard")
    assert stored(approved_profile, first["fact_id"]) is None
    with Session(approved_profile) as session:
        names = session.scalars(select(models.Technology.name)).all()
    assert "Pulumi" not in names
    assert "No fact is waiting" in run("verify-fact")
    assert call("add_credential", **changed)["fact_id"] == first["fact_id"]


def test_a_renewal_of_a_verified_certification_is_another_fact(
    approved_profile: Engine, copilot: Any
) -> None:
    sample = next(
        fact
        for fact in tomllib.loads(PROFILE.read_text(encoding="utf-8"))["facts"]
        if fact["key"] == "cert-cloud-architect"
    )
    renewal = Caller(copilot)(
        "add_credential",
        kind="certification",
        title=sample["title"],
        organization=sample["organization"],
        completed_on="2026-05",
    )
    assert "Verified." in run("verify-fact", renewal["fact_id"])


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"completed_on": None}, "give completed_on"),
        ({"completed_on": "2099"}, "in the future"),
        ({"completed_on": "2025-13"}, "month"),
        ({"in_progress": True}, "in progress"),
        ({"kind": "certification", "completed_on": None, "in_progress": True}, "in progress"),
        ({"expires_on": "2028"}, "only a certification"),
        ({"title": "   "}, "needs a title"),
        ({"evidence": "https://"}, "not a valid link"),
    ],
)
def test_a_proposal_that_cannot_be_true_is_rejected(
    approved_profile: Engine, copilot: Any, changes: dict[str, Any], message: str
) -> None:
    call = Caller(copilot)
    assert message in call.fails("add_credential", **{**COURSE, **changes})
    assert "No fact is waiting" in run("verify-fact")


def test_a_course_in_progress_says_so_and_is_not_proposed_twice(
    approved_profile: Engine, copilot: Any
) -> None:
    call = Caller(copilot)
    proposal = call("add_credential", **{**COURSE, "completed_on": None, "in_progress": True})
    assert (proposal["completed_on"], proposal["cv_line"]) == (None, f"{LINE} (in progress)")
    assert "Verified." in run("verify-fact", proposal["fact_id"])

    assert "as in progress" in call.fails("add_credential", **COURSE)
