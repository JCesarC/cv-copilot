import pytest
from anthropic_stub import StubServer

from copilot.domain import PostingAnalysis, Requirement, RequirementKind
from copilot.llm import LLMError
from copilot.pipeline.analysis import analyze_posting, discard_unquoted, is_excerpt

POSTING = """\
# Senior Backend Engineer

**Company:** Globex Payments

- 5 years or more of **Python**.
- You\N{RIGHT SINGLE QUOTATION MARK}ve run Google Cloud
  in production.
"""


def requirement(text: str, *technologies: str) -> Requirement:
    return Requirement(kind=RequirementKind.MUST, text=text, technologies=technologies)


def analysis(*requirements: Requirement, company: str | None = None) -> PostingAnalysis:
    return PostingAnalysis(
        company=company, title=None, seniority=None, location=None, requirements=requirements
    )


@pytest.mark.parametrize(
    "value",
    [
        "Globex Payments",
        "SENIOR BACKEND ENGINEER",
        "5 years or more of Python",
        "You've run Google Cloud in production.",
    ],
    ids=["exact", "other case", "without emphasis", "other quotes and line breaks"],
)
def test_copies_with_another_typography_are_excerpts(value: str) -> None:
    assert is_excerpt(value, POSTING)


@pytest.mark.parametrize(
    "value",
    ["Go", "3 years or more of Python", "Experience with Python", "Kubernetes", "."],
    ids=["part of a word", "other number", "paraphrase", "invented", "empty"],
)
def test_anything_else_is_not_an_excerpt(value: str) -> None:
    assert not is_excerpt(value, POSTING)


@pytest.mark.parametrize(
    ("value", "source", "expected"),
    [
        ("C", "Experience with C++", False),
        ("C++", "Experience with C++, not C#", True),
        (".NET", "Services in .NET.", True),
        ("Node", "Node.js", True),
    ],
)
def test_names_with_symbols(value: str, source: str, expected: bool) -> None:
    assert is_excerpt(value, source) is expected


def test_what_the_posting_does_not_say_is_discarded_and_listed() -> None:
    result = discard_unquoted(
        analysis(
            requirement("5 years or more of Python", "Python", "Django"),
            requirement("Experience with Rust", "Rust"),
            company="Hooli",
        ),
        POSTING,
    )

    assert result.analysis == analysis(requirement("5 years or more of Python", "Python"))
    assert result.discarded == (
        "company: Hooli",
        "technology: Django",
        "requirement: Experience with Rust",
    )


def test_technology_must_be_in_the_text_of_its_own_requirement() -> None:
    result = discard_unquoted(
        analysis(requirement("5 years or more of Python", "Google Cloud")), POSTING
    )

    assert result.discarded == ("technology: Google Cloud",)


def test_posting_is_sent_whole_and_the_answer_is_checked() -> None:
    answer = analysis(requirement("5 years or more of Python"), requirement("Rust"))
    server = StubServer(answer=answer.model_dump(mode="json"))

    result = analyze_posting(server.client(), POSTING)

    assert POSTING in server.requests[0]["messages"][0]["content"]
    assert result.analysis.requirements == (requirement("5 years or more of Python"),)
    assert result.discarded == ("requirement: Rust",)


def test_text_without_requirements_is_an_error() -> None:
    server = StubServer(answer=analysis().model_dump(mode="json"))

    with pytest.raises(LLMError, match="is this a job posting"):
        analyze_posting(server.client(), "Lorem ipsum")
