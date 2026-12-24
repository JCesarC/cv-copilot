"""The whole graph over the fictional profile, with prepared answers instead of the model."""

from collections.abc import Sequence
from dataclasses import replace
from typing import Any
from uuid import uuid4

import pytest
from fake_model import FakeModel, Line
from langsmith import tracing_context
from langsmith.utils import tracing_is_enabled

from copilot import render
from copilot.domain import MAX_LINE_ATTEMPTS, DraftLine, Language, LineRule, Section, Technology
from copilot.pipeline.graph import (
    LineProgress,
    Outcome,
    State,
    TailoringResult,
    route_after_checks,
    tailor,
)
from copilot.pipeline.selection import (
    MAX_LINES_PER_JOB,
    MAX_LINES_PER_JOB_WITH_ROOM,
    MAX_SKILLS,
    MAX_SKILLS_WITH_ROOM,
    PlannedLine,
)
from copilot.render import build_document
from evals.posting_analysis import load_cases
from evals.sample import CONTACT, load_sample_profile, tailoring_input

PROFILE = load_sample_profile()
CASE = next(case for case in load_cases() if case.posting == "backend-engineer.md")
GIVEN = tailoring_input(CASE, PROFILE)
QUEUES = "Experience with message queues such as SQS or RabbitMQ"
APPROVED = (
    "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day, with "
    "idempotent consumers and dead-letter queues."
)


def model(**changes: Any) -> FakeModel:
    return FakeModel(support={QUEUES: ("Designed the event pipeline",)}, **changes)


def run(fake: FakeModel) -> TailoringResult:
    return tailor(fake.server().client(), GIVEN)


def pipeline_line(result: TailoringResult) -> LineProgress:
    return next(line for line in result.lines if line.plan.source == APPROVED)


def rewrite(*texts: str) -> Any:
    """Draft the pipeline line with each text in turn, and keep the others as they are."""
    remaining = list(texts)

    def draft(line: Line) -> str:
        return remaining.pop(0) if line["approved_text"] == APPROVED else line["approved_text"]

    return draft


def test_approved_texts_pass_in_one_round() -> None:
    fake = model()

    result = run(fake)

    assert [name for name, _ in fake.calls] == ["coverage", "draft", "judge"]
    assert result.dropped == ()
    assert {line.attempts for line in result.lines} == {1}
    assert {line.plan.section for line in result.accepted} == set(Section)
    # The only fact that supports a requirement opens the experience.
    assert result.accepted[2].text == APPROVED


def test_only_experience_and_projects_are_adapted_and_the_judge_reads_every_line() -> None:
    fake = model()

    result = run(fake)

    (drafted,), (judged,) = fake.prompts("draft"), fake.prompts("judge")
    assert {line["section"] for line in drafted["lines"]} == {"experience", "projects"}
    assert drafted["lines"][0]["requirements"] == [QUEUES]
    assert [line["text"] for line in judged["lines"]] == [line.text for line in result.lines]


def test_a_good_rewrite_is_accepted() -> None:
    shorter = "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day."

    line = pipeline_line(run(model(draft=rewrite(shorter))))

    assert (line.outcome, line.text, line.attempts) == (Outcome.ACCEPTED, shorter, 1)


def test_a_rejected_line_is_drafted_again_with_the_reason_and_the_others_are_not() -> None:
    better = "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day."
    fake = model(draft=rewrite("Designed an event pipeline on Kafka.", better))

    result = run(fake)

    line = pipeline_line(result)
    assert (line.text, line.attempts) == (better, 2)
    first, second = fake.prompts("draft")
    assert len(first["lines"]) > 1
    (retried,) = second["lines"]
    assert retried["rejected_drafts"][0]["text"] == "Designed an event pipeline on Kafka."
    assert "Kafka" in retried["rejected_drafts"][0]["reasons"][0]
    # The rejected draft never reached the judge, and accepted lines are not judged twice.
    assert "Kafka" not in str(fake.prompts("judge"))
    assert [line["text"] for line in fake.prompts("judge")[1]["lines"]] == [better]


def test_the_judge_can_send_a_line_back() -> None:
    cut = "Processes 400,000 messages a day on Amazon SQS."
    fake = model(
        draft=rewrite(cut, APPROVED),
        judge=lambda line: "It does not say who." if line["text"] == cut else None,
    )

    line = pipeline_line(run(fake))

    assert (line.outcome, line.text, line.attempts) == (Outcome.ACCEPTED, APPROVED, 2)
    assert [r.rule for r in line.failures[0].rejections] == [LineRule.MEANING]


def test_a_draft_that_loses_a_number_or_a_technology_is_sent_back() -> None:
    better = "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day."
    fake = model(draft=rewrite("Designed an event pipeline with idempotent consumers.", better))

    line = pipeline_line(run(fake))

    assert (line.outcome, line.text, line.attempts) == (Outcome.ACCEPTED, better, 2)
    (rejection,) = line.failures[0].rejections
    assert rejection.rule is LineRule.LOST_DETAILS
    assert rejection.reason.endswith("400,000, Amazon SQS")


def test_a_detail_can_go_when_the_approved_text_was_rejected() -> None:
    cut = "Designed an event pipeline on Amazon SQS."
    fake = model(
        draft=rewrite(APPROVED, cut),
        judge=lambda line: "The number is wrong." if "400,000" in line["text"] else None,
    )

    line = pipeline_line(run(fake))

    assert (line.outcome, line.text) == (Outcome.ACCEPTED, cut)


def test_the_last_try_is_the_approved_text() -> None:
    fake = model(draft=rewrite("Led an event pipeline.", "Owned an event pipeline."))

    line = pipeline_line(run(fake))

    assert (line.outcome, line.text, line.attempts) == (Outcome.ACCEPTED, APPROVED, 3)
    assert len(fake.prompts("draft")) == 2


def test_a_line_is_dropped_after_two_retries_and_appears_in_the_result() -> None:
    fake = model(
        draft=rewrite(APPROVED, "Designed an event pipeline.", "Designed a pipeline."),
        judge=lambda line: "Unclear." if line["text"].startswith("Designed a") else None,
    )

    result = run(fake)

    (line,) = result.dropped
    assert line == pipeline_line(result)
    assert line.attempts == MAX_LINE_ATTEMPTS == 3
    assert line.text == "Designed a pipeline."
    assert line not in result.accepted
    assert len(result.accepted) == len(result.lines) - 1


def test_the_summary_opens_the_cv_as_it_was_approved() -> None:
    assert GIVEN.summary is not None

    fake = model(draft=lambda line: line["approved_text"])
    opening = run(fake).accepted[0]

    assert opening.plan.section is Section.SUMMARY
    assert opening.text == GIVEN.summary.text
    assert opening.plan.fact_ids == GIVEN.summary.fact_ids
    assert GIVEN.summary.text not in str(fake.prompts("draft"))
    assert len(fake.prompts("judge")[0]["lines"][0]["facts"]) == 2


def test_a_rejected_summary_is_dropped_at_once_and_never_rewritten() -> None:
    fake = model(judge=lambda line: "Too much." if line["section"] == "summary" else None)

    result = run(fake)

    (dropped,) = result.dropped
    assert (dropped.plan.section, dropped.attempts) == (Section.SUMMARY, 1)
    assert [name for name, _ in fake.calls] == ["coverage", "draft", "judge"]
    assert len(result.accepted) == len(result.lines) - 1


def test_without_a_summary_the_cv_starts_with_the_skills() -> None:
    result = tailor(model().server().client(), replace(GIVEN, summary=None))

    assert result.lines[0].plan.section is Section.SKILLS


def test_a_run_ends_even_if_nothing_is_ever_accepted() -> None:
    fake = model(judge=lambda line: "No.")

    result = run(fake)

    assert result.accepted == ()
    assert {line.attempts for line in result.lines[1:]} == {MAX_LINE_ATTEMPTS}
    assert len(fake.prompts("judge")) == MAX_LINE_ATTEMPTS


def test_facts_are_not_sent_to_langsmith() -> None:
    seen: list[object] = []

    def judge(line: Line) -> None:
        seen.append(tracing_is_enabled())

    # What LANGSMITH_TRACING=true does, without depending on how LangSmith caches the variable.
    with tracing_context(enabled=True):
        assert tracing_is_enabled()
        run(model(judge=judge))

    assert seen
    assert not any(seen)


def test_a_long_job_uses_the_room_of_its_page() -> None:
    # The fictional job with ten more achievements, all of them about the same requirement.
    pipeline = next(fact for fact in GIVEN.facts if fact.summary.startswith("Designed the event"))
    variant = next(variant for variant in GIVEN.variants if variant.fact_id == pipeline.id)
    facts = [pipeline.model_copy(update={"id": uuid4()}) for _ in range(10)]
    variants = [variant.model_copy(update={"id": uuid4(), "fact_id": fact.id}) for fact in facts]
    everything = {fact.id: 0.0 for fact in (*GIVEN.facts, *facts)}

    def count_pages(lines: Sequence[DraftLine]) -> int:
        cv = build_document(lines, all_facts, language=Language.EN, variants=all_variants)
        return render.count_pages(cv, CONTACT)

    all_facts, all_variants = (*GIVEN.facts, *facts), (*GIVEN.variants, *variants)
    given = replace(
        GIVEN,
        facts=all_facts,
        variants=all_variants,
        candidates={requirement.id: everything for requirement in GIVEN.requirements},
        count_pages=count_pages,
    )

    result = tailor(model().server().client(), given)

    lines = [line.line for line in result.accepted]
    long_job = [line for line in lines if line.text == APPROVED]
    # Every line takes two rows, so the page is full before the job reaches its limit.
    assert MAX_LINES_PER_JOB < len(long_job) < MAX_LINES_PER_JOB_WITH_ROOM
    assert len(result.left_out) == 11 - len(long_job)
    assert (count_pages(lines), count_pages([*lines, long_job[0]])) == (1, 2)


def test_skills_use_the_room_that_shorter_lines_leave() -> None:
    fact = GIVEN.facts[0]
    tools = [Technology(name=f"Tool{number:02}") for number in range(MAX_SKILLS_WITH_ROOM)]
    more = fact.model_copy(update={"technologies": (*fact.technologies, *tools)})
    facts = (more, *GIVEN.facts[1:])
    shorter = "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day."

    def letters(lines: Sequence[DraftLine]) -> int:
        return sum(len(line.text) for line in lines)

    def count_pages(lines: Sequence[DraftLine]) -> int:
        return 1 if letters(lines) <= length + 30 else 2

    # The page is full with the approved texts and the fewest skills, except for some letters.
    given = replace(GIVEN, facts=facts, technologies=(*GIVEN.technologies, *tools))
    approved = tailor(model().server().client(), replace(given, count_pages=letters))
    fewest = approved.lines[1].text
    length = letters([line.line for line in approved.lines])
    given = replace(given, count_pages=count_pages)

    kept, cut = (
        tailor(model(**changes).server().client(), given)
        for changes in ({}, {"draft": rewrite(shorter)})
    )

    assert fewest.count(",") + 1 == MAX_SKILLS
    before, after = kept.lines[1], cut.lines[1]
    assert MAX_SKILLS < before.text.count(",") + 1 < after.text.count(",") + 1
    assert after.text.startswith(before.text)
    assert after.text == after.plan.source  # It is not shown as a rewrite.
    assert {count_pages([line.line for line in r.accepted]) for r in (kept, cut)} == {1}


def test_a_skill_that_was_rejected_does_not_come_back() -> None:
    def judge(line: Line) -> str | None:
        return "Not Docker." if "Docker" in line["text"] and line["section"] == "skills" else None

    def draft(line: Line) -> str:
        return str(line["approved_text"]).replace("Docker, ", "")

    skills = run(model(judge=judge, draft=draft)).lines[1]

    assert (skills.outcome, skills.attempts) == (Outcome.ACCEPTED, 2)
    assert "Docker" not in skills.text


PLAN = PlannedLine(section=Section.EXPERIENCE, source="Text", fact_ids=())
PENDING = LineProgress(PLAN)
ACCEPTED = replace(PENDING, draft="Text", accepted=True)
DROPPED = replace(PENDING, failures=(None,) * MAX_LINE_ATTEMPTS)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        ((), "finished"),
        ((ACCEPTED, DROPPED), "finished"),
        ((ACCEPTED, PENDING), "draft"),
        ((replace(PENDING, failures=DROPPED.failures[1:]),), "draft"),
    ],
    ids=["no lines", "all decided", "one pending", "one try left"],
)
def test_route_after_checks(lines: tuple[LineProgress, ...], expected: str) -> None:
    assert route_after_checks(State(lines=lines)) == expected


def test_outcome_of_a_line() -> None:
    assert [line.outcome for line in (PENDING, ACCEPTED, DROPPED)] == [*Outcome]
