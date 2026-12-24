"""The whole graph over the fictional profile, with prepared answers instead of the model."""

from dataclasses import replace
from typing import Any

import pytest
from fake_model import FakeModel, Line
from langsmith import tracing_context
from langsmith.utils import tracing_is_enabled

from copilot.domain import MAX_LINE_ATTEMPTS, LineRule, Section, Technology
from copilot.pipeline.graph import (
    LineProgress,
    Outcome,
    State,
    TailoringInput,
    TailoringResult,
    route_after_checks,
    tailor,
)
from copilot.pipeline.selection import (
    MAX_SKILLS,
    MAX_SKILLS_WITH_ROOM,
    PageCounter,
    PlannedLine,
)
from evals.posting_analysis import load_cases
from evals.sample import every_character_counts, load_sample_profile, tailoring_input

PROFILE = load_sample_profile()
CASE = next(case for case in load_cases() if case.posting == "backend-engineer.md")
FITS = tailoring_input(CASE, PROFILE)
"""The CV fits in one page with the approved texts."""
GIVEN = replace(FITS, count_pages=every_character_counts)
"""Every cut saves room, so the model is asked for shorter lines and what it cuts stays."""
QUEUES = "Experience with message queues such as SQS or RabbitMQ"
APPROVED = (
    "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day, with "
    "idempotent consumers and dead-letter queues."
)


def model(**changes: Any) -> FakeModel:
    return FakeModel(support={QUEUES: ("Designed the event pipeline",)}, **changes)


def run(fake: FakeModel, given: TailoringInput = GIVEN) -> TailoringResult:
    return tailor(fake.server().client(), given)


def pipeline_line(result: TailoringResult) -> LineProgress:
    return next(line for line in result.lines if line.plan.source == APPROVED)


def rewrite(*texts: str) -> Any:
    """Draft the pipeline line with each text in turn, and keep the others as they are."""
    remaining = list(texts)

    def draft(line: Line) -> str:
        return remaining.pop(0) if line["approved_text"] == APPROVED else line["approved_text"]

    return draft


def test_approved_texts_that_fit_in_a_page_are_not_drafted() -> None:
    fake = model(draft=lambda line: "Cut.")

    result = run(fake, FITS)

    assert [name for name, _ in fake.calls] == ["coverage", "judge"]
    assert all(line.text == line.plan.source for line in result.accepted)
    assert result.dropped == ()


def test_approved_texts_pass_in_one_round() -> None:
    fake = model()

    result = run(fake)

    assert [name for name, _ in fake.calls] == ["coverage", "draft", "judge"]
    assert result.dropped == ()
    assert {line.attempts for line in result.lines} == {1}
    assert {line.plan.section for line in result.accepted} == set(Section)
    # The only fact that supports a requirement opens the experience.
    assert result.accepted[3].text == APPROVED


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


SHORTER = "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day."


def test_a_cut_that_saves_no_page_gives_way_to_the_approved_text() -> None:
    fake = model(draft=rewrite(SHORTER))

    line = pipeline_line(run(fake, replace(GIVEN, count_pages=lambda lines: 2)))

    assert (line.text, line.attempts, line.why_not_approved) == (APPROVED, 1, ())
    # It is judged like any draft before it goes back.
    again = fake.prompts("judge")[1]["lines"]
    assert [item["text"] for item in again] == [APPROVED]


def test_when_one_cut_is_enough_the_line_that_is_read_first_keeps_its_text() -> None:
    def cut_the_end(line: Line) -> str:
        approved = str(line["approved_text"])
        for end in (", with idempotent consumers and dead-letter queues", " with parallel jobs"):
            if end in approved:
                return approved[: approved.index(end)] + "."
        return approved

    all_cut = run(model(draft=cut_the_end))
    first, second = (line for line in all_cut.accepted if line.text != line.plan.source)
    saved = every_character_counts([line.line for line in all_cut.accepted])
    room = len(first.plan.source) - len(first.text)
    given = replace(
        FITS, count_pages=lambda lines: 1 + (every_character_counts(lines) > saved + room)
    )

    result = run(model(draft=cut_the_end), given)

    texts = {line.plan: line.text for line in result.accepted}
    assert texts[first.plan] == first.plan.source
    assert texts[second.plan] == second.text


def test_an_approved_text_that_the_judge_rejects_does_not_come_back() -> None:
    fake = model(
        draft=rewrite(SHORTER),
        judge=lambda line: "Too much." if line["text"] == APPROVED else None,
    )

    line = pipeline_line(run(fake, replace(GIVEN, count_pages=lambda lines: 2)))

    assert (line.outcome, line.text, line.attempts) == (Outcome.ACCEPTED, SHORTER, 1)
    assert [r.reason for r in line.why_not_approved] == ["Too much."]


def test_a_detail_can_go_when_the_approved_text_was_rejected() -> None:
    cut = "Designed an event pipeline on Amazon SQS."
    fake = model(
        draft=rewrite(APPROVED, cut),
        judge=lambda line: "The number is wrong." if "400,000" in line["text"] else None,
    )

    line = pipeline_line(run(fake, replace(GIVEN, count_pages=lambda lines: 2)))

    assert (line.outcome, line.text) == (Outcome.ACCEPTED, cut)
    # The approved text already failed, so it is not offered to the judge a third time.
    assert len(fake.prompts("judge")) == 2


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
    opening = run(fake).accepted[1]

    assert opening.plan.section is Section.SUMMARY
    assert opening.text == GIVEN.summary.text
    assert opening.plan.fact_ids == GIVEN.summary.fact_ids
    assert GIVEN.summary.text not in str(fake.prompts("draft"))
    assert len(fake.prompts("judge")[0]["lines"][1]["facts"]) == 2


def test_a_rejected_summary_is_dropped_at_once_and_never_rewritten() -> None:
    fake = model(judge=lambda line: "Too much." if line["section"] == "summary" else None)

    result = run(fake)

    (dropped,) = result.dropped
    assert (dropped.plan.section, dropped.attempts) == (Section.SUMMARY, 1)
    assert [name for name, _ in fake.calls] == ["coverage", "draft", "judge"]
    assert len(result.accepted) == len(result.lines) - 1


def test_without_a_summary_the_cv_starts_with_the_skills() -> None:
    result = tailor(model().server().client(), replace(GIVEN, headline=None, summary=None))

    assert result.lines[0].plan.section is Section.SKILLS


def test_the_headline_goes_first_as_it_was_approved() -> None:
    assert GIVEN.headline is not None

    fake = model()
    first = run(fake).accepted[0]

    assert first.plan.section is Section.HEADLINE
    assert first.text == GIVEN.headline.text
    (drafted,) = fake.prompts("draft")
    assert GIVEN.headline.text not in [line["approved_text"] for line in drafted["lines"]]


def test_a_rejected_headline_is_dropped_at_once_and_never_rewritten() -> None:
    fake = model(judge=lambda line: "Too much." if line["section"] == "headline" else None)

    result = run(fake)

    (dropped,) = result.dropped
    assert (dropped.plan.section, dropped.attempts) == (Section.HEADLINE, 1)
    assert result.accepted[0].plan.section is Section.SUMMARY


def test_a_run_ends_even_if_nothing_is_ever_accepted() -> None:
    fake = model(judge=lambda line: "No.")

    result = run(fake)

    assert result.accepted == ()
    assert {line.attempts for line in result.lines[2:]} == {MAX_LINE_ATTEMPTS}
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


def test_skills_use_the_room_that_shorter_lines_leave() -> None:
    fact = GIVEN.facts[0]
    tools = [Technology(name=f"Tool{number:02}") for number in range(MAX_SKILLS_WITH_ROOM)]
    more = fact.model_copy(update={"technologies": (*fact.technologies, *tools)})
    facts = (more, *GIVEN.facts[1:])
    shorter = "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day."

    given = replace(GIVEN, facts=facts, technologies=(*GIVEN.technologies, *tools))
    approved = run(model(), given)
    fewest = approved.lines[2].text
    length = every_character_counts([line.line for line in approved.lines])

    def page_of(letters: int) -> PageCounter:
        return lambda lines: 1 + (every_character_counts(lines) > letters)

    # A page that the approved texts and the fewest skills fill, and one too small for them.
    full, cut = (
        run(model(draft=rewrite(shorter)), replace(given, count_pages=page_of(letters)))
        for letters in (length, length - 10)
    )

    assert fewest.count(",") + 1 == MAX_SKILLS
    before, after = full.lines[2], cut.lines[2]
    assert before.text == fewest
    assert after.text.count(",") + 1 > MAX_SKILLS
    assert after.text.startswith(before.text)
    assert after.text == after.plan.source  # It is not shown as a rewrite.
    assert pipeline_line(cut).text == shorter
    assert page_of(length - 10)([line.line for line in cut.accepted]) == 1


def test_a_skill_that_was_rejected_does_not_come_back() -> None:
    def judge(line: Line) -> str | None:
        return "Not Docker." if "Docker" in line["text"] and line["section"] == "skills" else None

    def draft(line: Line) -> str:
        return str(line["approved_text"]).replace("Docker, ", "")

    skills = run(model(judge=judge, draft=draft)).lines[2]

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
