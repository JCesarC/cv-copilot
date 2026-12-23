"""The scoring of the evals and their annotations. The evals themselves call the model."""

import pytest

from copilot.domain import PostingAnalysis, Requirement, RequirementKind
from copilot.pipeline.analysis import AnalysisResult, discard_unquoted
from evals.posting_analysis import POSTINGS, Case, Count, load_cases, score

CASES = load_cases()


def requirement(text: str, *technologies: str, kind: str = "must") -> Requirement:
    return Requirement(kind=RequirementKind(kind), text=text, technologies=technologies)


def analysis(*requirements: Requirement, title: str | None = None) -> PostingAnalysis:
    return PostingAnalysis(
        company=None, title=title, seniority=None, location=None, requirements=requirements
    )


def test_every_fictional_posting_has_a_case() -> None:
    assert {case.posting for case in CASES} == {path.name for path in POSTINGS.iterdir()}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.posting)
def test_annotations_are_excerpts_and_get_a_perfect_score(case: Case) -> None:
    result = discard_unquoted(case.expected, case.text)

    assert result.discarded == ()
    perfect = score(case.expected, result)
    assert perfect.problems == ()
    assert perfect.requirements.f1 == perfect.technologies.f1 == perfect.details.f1 == 1


def test_missing_and_extra_requirements_lower_the_score() -> None:
    expected = analysis(requirement("Fluent English"), requirement("Experience with Go", "Go"))
    actual = analysis(requirement("Experience with Go", "Go"), requirement("Free lunch"))

    result = score(expected, AnalysisResult(actual, ()))

    assert result.requirements == Count(expected=2, returned=2, right=1)
    assert result.requirements.f1 == 0.5
    assert result.problems == ("missing: Fluent English", "not expected: Free lunch")


def test_an_excerpt_cut_at_another_place_is_the_same_requirement() -> None:
    expected = analysis(requirement("Ideally you have worked with Next.js before", kind="nice"))
    actual = analysis(requirement("you have worked with Next.js", kind="must"))

    result = score(expected, AnalysisResult(actual, ()))

    assert result.requirements.f1 == 1
    assert result.kinds.f1 == 0


def test_one_returned_requirement_does_not_count_twice() -> None:
    expected = analysis(requirement("Python and SQL"), requirement("Python and Go"))
    actual = analysis(requirement("Python and SQL"))

    assert score(expected, AnalysisResult(actual, ())).requirements.right == 1


def test_wrong_details_technologies_and_discarded_values_are_reported() -> None:
    expected = analysis(requirement("Go or Rust", "Go", "Rust"), title="Engineer")
    actual = analysis(requirement("Go or Rust", "Go"), title="Senior Engineer")

    result = score(expected, AnalysisResult(actual, ("company: Hooli",)))

    assert result.details == Count(expected=4, returned=4, right=3)
    assert result.technologies == Count(expected=2, returned=1, right=1)
    assert result.discarded == 1
    assert result.problems == (
        "missing technology: rust",
        "title: Senior Engineer instead of Engineer",
        "discarded company: Hooli",
    )
