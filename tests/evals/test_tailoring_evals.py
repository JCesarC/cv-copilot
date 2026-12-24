"""The labels of the tailoring evals and their scoring. The evals themselves call the model."""

from uuid import uuid4

import pytest
from fake_model import FakeModel

from copilot.domain import (
    CoverageStatus,
    DraftLine,
    Language,
    LineRule,
    Rejection,
    RequirementCoverage,
    Section,
)
from copilot.pipeline.graph import tailor
from copilot.validation import validate_line
from evals.coverage import (
    describe_coverage,
    load_coverage_cases,
    run_coverage,
    score_coverage,
)
from evals.posting_analysis import load_cases
from evals.sample import load_sample_profile, tailoring_input
from evals.tailoring import (
    LabeledLine,
    describe_judge,
    describe_result,
    load_labeled_lines,
    score_judge,
)

PROFILE = load_sample_profile()
LINES = load_labeled_lines()
REJECTION = Rejection(rule=LineRule.MEANING, reason="Because.")


@pytest.mark.parametrize("item", LINES, ids=lambda item: item.text)
def test_labeled_lines_get_past_the_deterministic_rules(item: LabeledLine) -> None:
    # Otherwise they would never reach the judge, and the eval would measure nothing.
    fact = PROFILE.facts[item.fact]
    line = DraftLine(section=Section.EXPERIENCE, text=item.text, fact_ids=(fact.id,))

    assert validate_line(line, [fact], known_technologies=PROFILE.technologies) == ()
    assert item.supported or item.why


def test_judge_score_separates_both_kinds_of_error() -> None:
    bad = LabeledLine(fact="x", text="Led", supported=False, why="contributed is not led")
    good = LabeledLine(fact="x", text="Contributed", supported=True)

    perfect = score_judge([bad, good], [REJECTION, None])
    inverted = score_judge([bad, good], [None, REJECTION])

    assert perfect.agreement == 1
    assert (inverted.agreement, inverted.missed, inverted.refused) == (
        0,
        (bad,),
        ((good, REJECTION),),
    )
    assert "accepted, but contributed is not led: Led" in "\n".join(describe_judge(inverted))


def test_coverage_score_separates_overstating_from_understating() -> None:
    cases = load_coverage_cases()
    fact_ids = (next(iter(PROFILE.facts.values())).id,)

    def answers(*statuses: CoverageStatus) -> list[RequirementCoverage]:
        return [
            RequirementCoverage(
                requirement_id=uuid4(),
                status=status,
                rationale="Because.",
                fact_ids=() if status is CoverageStatus.GAP else fact_ids,
            )
            for status in statuses
        ]

    right = score_coverage(cases, answers(*(case.status for case in cases)))
    generous = score_coverage(cases, answers(*(CoverageStatus.COVERED for _ in cases)))
    strict = score_coverage(cases, answers(*(CoverageStatus.GAP for _ in cases)))

    assert right.agreement == 1
    partial = [case for case in cases if case.status is CoverageStatus.PARTIAL]
    assert [case for case, _ in generous.overstated] == partial
    assert generous.understated == ()
    assert (strict.overstated, len(strict.understated)) == ((), len(cases))
    assert "overstated, covered instead of partial" in "\n".join(describe_coverage(generous))


def test_every_coverage_case_reaches_the_model_with_its_facts() -> None:
    fake = FakeModel()

    score = run_coverage(fake.server().client(), PROFILE)

    (prompt,) = fake.prompts("coverage")
    shown = [len(item["facts"]) for item in prompt["requirements"]]
    assert shown == [len(case.facts) for case in load_coverage_cases()]
    assert score.overstated == ()


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case.posting)
def test_the_sample_runs_through_the_pipeline(case: object, language: Language) -> None:
    given = tailoring_input(case, PROFILE, language=language)  # type: ignore[arg-type]

    result = tailor(FakeModel().server().client(), given)

    assert result.accepted
    assert result.dropped == ()
    assert "0 dropped" in "\n".join(describe_result(given, result, PROFILE))
