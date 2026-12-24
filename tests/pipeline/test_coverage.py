import json
from datetime import date
from typing import Any
from uuid import uuid4

import pytest
from anthropic_stub import StubServer
from pydantic import ValidationError

from copilot.domain import (
    CoverageStatus,
    PostingRequirement,
    RequirementCoverage,
    RequirementKind,
)
from copilot.llm import LARGER_MODEL, MODE_VARIABLE, MODEL, LLMError
from copilot.pipeline.coverage import UNSUPPORTED, assess_coverage
from evals.sample import load_sample_profile

PROFILE = load_sample_profile()
FACTS = tuple(PROFILE.facts.values())
PIPELINE = PROFILE.facts["acme-event-pipeline"]
ON_CALL = PROFILE.facts["acme-on-call"]


@pytest.fixture(autouse=True)
def default_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(MODE_VARIABLE, raising=False)


def requirement(text: str) -> PostingRequirement:
    return PostingRequirement(id=uuid4(), kind=RequirementKind.MUST, text=text, technologies=())


QUEUES, KAFKA = requirement("Message queues"), requirement("Kafka")
CANDIDATES = {QUEUES.id: {PIPELINE.id: 0.03, ON_CALL.id: 0.01}, KAFKA.id: {PIPELINE.id: 0.02}}


def answer(reference: str, status: str, *facts: str, rationale: str = "Because.") -> dict[str, Any]:
    return {
        "requirement": reference,
        "status": status,
        "facts": list(facts),
        "rationale": rationale,
    }


def assess(*answers: dict[str, Any]) -> tuple[StubServer, tuple[RequirementCoverage, ...]]:
    server = StubServer(answer={"requirements": list(answers)})
    result = assess_coverage(
        server.client(), (QUEUES, KAFKA), FACTS, CANDIDATES, today=date(2026, 1, 15)
    )
    return server, result


def reference_of(server: StubServer, summary: str) -> str:
    facts = json.loads(server.requests[0]["messages"][0]["content"])["facts"]
    return next(str(name) for name, fact in facts.items() if fact["summary"] == summary)


def test_answers_are_matched_to_their_requirements_and_facts() -> None:
    server, _ = assess(answer("R1", "gap"), answer("R2", "gap"))
    pipeline = reference_of(server, PIPELINE.summary)

    _, (queues, kafka) = assess(
        answer("R2", "gap", rationale="Nothing about Kafka."), answer("R1", "covered", pipeline)
    )

    assert (queues.requirement_id, queues.status) == (QUEUES.id, CoverageStatus.COVERED)
    assert queues.fact_ids == (PIPELINE.id,)
    assert (kafka.requirement_id, kafka.status) == (KAFKA.id, CoverageStatus.GAP)
    assert kafka.rationale == "Nothing about Kafka."


def test_coverage_uses_the_larger_model() -> None:
    server, _ = assess(answer("R1", "gap"), answer("R2", "gap"))

    assert server.requests[0]["model"] == LARGER_MODEL


def test_the_economy_mode_measures_with_the_small_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(MODE_VARIABLE, "economy")

    server, _ = assess(answer("R1", "gap"), answer("R2", "gap"))

    assert server.requests[0]["model"] == MODEL
    assert server.requests[0]["output_config"]["effort"] == "high"


def test_only_found_facts_are_shown_with_the_date() -> None:
    server, _ = assess(answer("R1", "gap"), answer("R2", "gap"))

    prompt = json.loads(server.requests[0]["messages"][0]["content"])
    summaries = {fact["summary"] for fact in prompt["facts"].values()}
    assert summaries == {PIPELINE.summary, ON_CALL.summary}
    assert [len(item["facts"]) for item in prompt["requirements"]] == [2, 1]
    assert prompt["today"] == "2026-01-15"


def test_the_dates_of_a_project_are_not_shown() -> None:
    # Whatever the model does, it cannot add them to the years of experience.
    project = PROFILE.facts["project-trail-alerts"]
    server = StubServer(answer={"requirements": [answer("R1", "gap")]})
    candidates = {QUEUES.id: {project.id: 0.02, PIPELINE.id: 0.01}}

    assess_coverage(server.client(), (QUEUES,), FACTS, candidates, today=date(2026, 1, 15))

    content = server.requests[0]["messages"][0]["content"]
    facts = {fact["summary"]: fact for fact in json.loads(content)["facts"].values()}
    assert facts[project.summary]["kind"] == "project"
    assert "dates" not in facts[project.summary]
    assert "dates" in facts[PIPELINE.summary]
    assert "2016" not in content


def test_support_from_a_fact_that_was_not_found_is_a_gap() -> None:
    server, _ = assess(answer("R1", "gap"), answer("R2", "gap"))
    on_call = reference_of(server, ON_CALL.summary)

    _, (queues, kafka) = assess(answer("R1", "partial", "F9"), answer("R2", "covered", on_call))

    assert (queues.status, queues.rationale) == (CoverageStatus.GAP, UNSUPPORTED)
    assert (kafka.status, kafka.fact_ids) == (CoverageStatus.GAP, ())


def test_a_gap_keeps_no_facts() -> None:
    _, (queues, _) = assess(answer("R1", "gap", "F1", "F2"), answer("R2", "gap"))

    assert queues.fact_ids == ()


@pytest.mark.parametrize(
    "references", [["R1"], ["R1", "R1"], ["R1", "R2", "R3"], ["R1", "R2", "R2"]]
)
def test_an_incomplete_answer_is_an_error(references: list[str]) -> None:
    with pytest.raises(LLMError, match="exactly one answer"):
        assess(*(answer(reference, "gap") for reference in references))


@pytest.mark.parametrize(
    ("status", "facts"), [(CoverageStatus.GAP, (uuid4(),)), (CoverageStatus.COVERED, ())]
)
def test_coverage_type_does_not_allow_contradictions(status: CoverageStatus, facts: Any) -> None:
    with pytest.raises(ValidationError, match="a gap has no facts"):
        RequirementCoverage(
            requirement_id=uuid4(), status=status, rationale="Because.", fact_ids=facts
        )
