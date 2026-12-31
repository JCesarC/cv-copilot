"""An example keeps the whole run: what was accepted, what was rejected and why.

The runs come from the graph over the fictional profile, with prepared answers instead of the model.
"""

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from fake_model import FakeModel
from test_graph import APPROVED, CASE, FITS, QUEUES, model, rewrite, run

from copilot.demo.example import (
    Example,
    ExampleLine,
    ExamplePosting,
    RejectedDraft,
    RunInfo,
    build_example,
)
from copilot.domain import (
    CoverageStatus,
    Fact,
    LineRule,
    PostingRequirement,
    Rejection,
    RequirementCoverage,
    Section,
)
from copilot.pipeline.graph import Failure, LineProgress, TailoringResult
from copilot.pipeline.selection import PlannedLine
from copilot.render import build_document

ON_CALL = "Comfortable owning a service from design to on-call"
SHORTER = "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day."


def example(
    result: TailoringResult,
    *,
    requirements: Sequence[PostingRequirement] = FITS.requirements,
    facts: Sequence[Fact] = FITS.facts,
) -> Example:
    return build_example(
        result,
        id="senior-backend--backend-engineer",
        profile="senior-backend",
        posting=ExamplePosting(title=CASE.title, company=CASE.company, text=CASE.text),
        requirements=requirements,
        facts=facts,
        role=FITS.role,
        language=FITS.language,
        run=RunInfo(
            recorded_at=datetime(2026, 1, 15, 12, 30, tzinfo=UTC),
            commit="0123abc",
            models=("small-model", "large-model"),
            seconds=48,
        ),
    )


def shortened() -> TailoringResult:
    """A line is accepted at the second try."""
    return run(model(draft=rewrite("Designed an event pipeline on Kafka.", SHORTER)))


def refused() -> TailoringResult:
    """A line is shortened, and the judge does not let its approved text come back."""
    judge = {APPROVED: "Unclear."}
    return run(model(draft=rewrite(SHORTER), judge=lambda line: judge.get(line["text"])))


def dropped() -> TailoringResult:
    """A line fails its three tries."""
    return run(
        model(
            draft=rewrite(APPROVED, "Designed an event pipeline.", "Designed a pipeline."),
            judge=lambda line: "Unclear." if line["text"].startswith("Designed a") else None,
        )
    )


def older_job_first() -> TailoringResult:
    """The most relevant job is not the current one."""
    return run(FakeModel(support={ON_CALL: ("Migrated 9 services from virtu",)}), FITS)


def planned(text: str, fact: Fact) -> PlannedLine:
    return PlannedLine(section=Section.EXPERIENCE, source=text, fact_ids=(fact.id,))


def pipeline_line(built: Example) -> ExampleLine:
    return next(line for line in built.lines if line.approved_text == APPROVED)


def test_every_requirement_has_its_coverage_in_the_order_of_the_posting() -> None:
    built = example(run(model()))

    assert len(built.requirements) == 7
    assert [(r.kind, r.text, r.technologies) for r in built.requirements] == [
        (r.kind, r.text, r.technologies) for r in CASE.requirements
    ]
    (covered,) = (r for r in built.requirements if r.text == QUEUES)
    assert covered.status is CoverageStatus.COVERED
    assert covered.rationale == "Because the test says so."
    (fact_id,) = covered.fact_ids
    (fact,) = (fact for fact in built.facts if fact.id == fact_id)
    assert fact.summary.startswith("Designed the event pipeline")
    gaps = [r for r in built.requirements if r.text != QUEUES]
    assert [(r.status, r.fact_ids) for r in gaps] == [(CoverageStatus.GAP, ())] * 6


def test_the_coverage_is_joined_by_id_and_not_by_position() -> None:
    built = example(run(model()), requirements=FITS.requirements[::-1])

    assert [r.text for r in built.requirements] == [r.text for r in CASE.requirements[::-1]]
    assert [r.text for r in built.requirements if r.fact_ids] == [QUEUES]


def test_a_line_keeps_the_draft_that_was_rejected_before() -> None:
    line = pipeline_line(example(shortened()))

    assert (line.text, line.approved_text) == (SHORTER, APPROVED)
    (rejected,) = line.rejected
    assert rejected.text == "Designed an event pipeline on Kafka."
    assert any("Kafka" in rejection.reason for rejection in rejected.rejections)


def test_an_approved_text_that_could_not_come_back_is_a_rejected_text() -> None:
    result = refused()
    (progress,) = (line for line in result.accepted if line.plan.source == APPROVED)
    assert progress.failures == ()

    line = pipeline_line(example(result))

    assert (line.text, line.approved_text) == (SHORTER, APPROVED)
    assert line.rejected == (
        RejectedDraft(
            text=APPROVED, rejections=(Rejection(rule=LineRule.MEANING, reason="Unclear."),)
        ),
    )


def test_the_current_job_goes_first_as_in_the_pdf() -> None:
    result = older_job_first()
    organizations = {fact.id: fact.organization for fact in FITS.facts}
    in_result = [
        organizations[line.plan.fact_ids[0]]
        for line in result.accepted
        if line.plan.section is Section.EXPERIENCE
    ]
    assert in_result[0] == "Example Logistics"

    built = example(result)

    experience = [line for line in built.lines if line.section is Section.EXPERIENCE]
    acme = in_result.count("Acme Robotics")
    assert 0 < acme < len(in_result)
    assert [organizations[line.fact_ids[0]] for line in experience] == [
        *["Acme Robotics"] * acme,
        *["Example Logistics"] * (len(in_result) - acme),
    ]
    assert [line.text for line in experience] == printed_experience(result, FITS.facts)
    # Only the jobs move.
    assert [line.section for line in built.lines] == [line.plan.section for line in result.accepted]
    assert [line.text for line in built.lines if line.section is not Section.EXPERIENCE] == [
        line.text for line in result.accepted if line.plan.section is not Section.EXPERIENCE
    ]


def test_jobs_with_the_same_dates_are_not_mixed() -> None:
    job = next(fact for fact in FITS.facts if fact.organization == "Acme Robotics")
    start = date(2022, 3, 1)
    facts = [
        job.model_copy(update={"id": uuid4(), "organization": name, "start_date": start})
        for name in ("Acme Robotics", "Globex", "Acme Robotics")
    ]
    lines = tuple(
        LineProgress(planned(text, fact), draft=text, accepted=True)
        for text, fact in zip(("First.", "Second.", "Third."), facts, strict=True)
    )
    result = TailoringResult(coverage=(), lines=lines, without_variant=(), left_out=())

    built = example(result, requirements=(), facts=facts)

    assert [line.text for line in built.lines] == ["First.", "Third.", "Second."]
    assert [line.text for line in built.lines] == printed_experience(result, facts)


def printed_experience(result: TailoringResult, facts: Sequence[Fact]) -> list[str]:
    document = build_document(
        [line.line for line in result.accepted],
        facts,
        language=FITS.language,
        variants=FITS.variants,
    )
    (section,) = (item for item in document.sections if item.kind is Section.EXPERIENCE)
    return [item.text for entry in section.entries for item in entry.items]


def test_a_dropped_line_keeps_its_three_tries() -> None:
    built = example(dropped())

    (line,) = built.dropped
    assert (line.text, line.approved_text) == ("Designed a pipeline.", APPROVED)
    assert [rejected.text for rejected in line.rejected] == [
        APPROVED,
        "Designed an event pipeline.",
        "Designed a pipeline.",
    ]
    assert all(rejected.rejections for rejected in line.rejected)
    assert all(kept.approved_text != APPROVED for kept in built.lines)


def test_a_run_without_rejections_shows_none() -> None:
    built = example(run(model(), FITS))

    assert built.dropped == ()
    assert built.lines
    assert all(line.rejected == () for line in built.lines)


@pytest.mark.parametrize("finished", [shortened, refused, dropped, older_job_first])
def test_the_facts_are_the_cited_ones_in_their_order(
    finished: Callable[[], TailoringResult],
) -> None:
    unused = FITS.facts[0].model_copy(update={"id": uuid4()})

    built = example(finished(), facts=(unused, *FITS.facts))

    cited = {fact_id for requirement in built.requirements for fact_id in requirement.fact_ids}
    cited.update(fact_id for line in (*built.lines, *built.dropped) for fact_id in line.fact_ids)
    assert [fact.id for fact in built.facts] == [fact.id for fact in FITS.facts if fact.id in cited]
    assert cited == {fact.id for fact in built.facts}


def test_a_fact_that_is_cited_in_one_place_only_is_kept() -> None:
    by_requirement, by_line, by_dropped, _ = facts = FITS.facts[:4]
    requirement = FITS.requirements[0]
    rejection = Rejection(rule=LineRule.MEANING, reason="Unclear.")
    result = TailoringResult(
        coverage=(
            RequirementCoverage(
                requirement_id=requirement.id,
                status=CoverageStatus.PARTIAL,
                rationale="Some of it.",
                fact_ids=(by_requirement.id,),
            ),
        ),
        lines=(
            LineProgress(planned("Kept.", by_line), draft="Kept.", accepted=True),
            LineProgress(
                planned("Dropped.", by_dropped), failures=(Failure("Dropped.", (rejection,)),) * 3
            ),
        ),
        without_variant=(),
        left_out=(),
    )

    built = example(result, requirements=(requirement,), facts=facts)

    assert [line.text for line in built.dropped] == ["Dropped."]
    assert [fact.id for fact in built.facts] == [by_requirement.id, by_line.id, by_dropped.id]


def test_a_fact_shows_its_dates_as_the_pdf_does() -> None:
    built = example(run(model()))

    (pipeline,) = (fact for fact in built.facts if fact.summary.startswith("Designed the event"))
    assert (pipeline.title, pipeline.organization, pipeline.period) == (
        "Senior Backend Engineer",
        "Acme Robotics",
        "March 2022 \N{EN DASH} Present",
    )


@pytest.mark.parametrize("finished", [shortened, refused, dropped, older_job_first])
def test_the_json_gives_the_same_example_back(
    finished: Callable[[], TailoringResult],
) -> None:
    built = example(finished())

    assert built.schema_version == 1
    assert Example.model_validate_json(built.model_dump_json()) == built


def test_the_json_has_no_contact_details_and_no_evidence() -> None:
    built = example(run(model()))

    shown = {fact.id for fact in built.facts}
    evidence = [item.reference for fact in FITS.facts if fact.id in shown for item in fact.evidence]
    assert any("example.com/ada" in reference for reference in evidence)
    saved = built.model_dump_json()
    assert "ada@example.com" not in saved
    assert "example.com/ada" not in saved
