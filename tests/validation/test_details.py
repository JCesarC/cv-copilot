import pytest
from fact_factories import count, duration, make_fact, make_line, percentage

from copilot.domain import LineRule, Technology
from copilot.validation import check_details

SQS = Technology(name="Amazon SQS", aliases=("SQS",))
PYTHON = Technology(name="Python")
FACT = make_fact(
    metrics=(count("10"), percentage("40"), duration("25", "minute"), duration("8", "minute")),
    technologies=(SQS, PYTHON),
)
APPROVED = (
    "Moved 10+ queues to Amazon SQS in Python, cutting costs by 40% and runs from 25 to 8 minutes"
)


def lost(text: str) -> str | None:
    rejection = check_details(make_line(text, FACT), APPROVED, [FACT], [SQS, PYTHON, SQS])
    if rejection is None:
        return None
    assert rejection.rule is LineRule.LOST_DETAILS
    return rejection.reason.split(": ")[1]


@pytest.mark.parametrize(
    "text",
    [
        APPROVED,
        "Cutting costs by 40% and runs from 25 to 8 minutes, moved 10+ queues to SQS in Python",
        "Moved 10 queues to SQS in Python: 40%, 25 minutes to 8 minutes",
    ],
    ids=["same", "reordered", "shorter"],
)
def test_a_line_with_every_detail_passes(text: str) -> None:
    assert lost(text) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Moved 10+ queues to SQS in Python, cutting runs from 25 to 8 minutes", "40%"),
        ("Moved 10+ queues to SQS in Python, cutting costs by 40% and runs to 8 minutes", "25"),
        ("Moved 10+ queues in Python, cutting costs by 40%, runs from 25 to 8 minutes", "Amazon"),
        ("Moved queues to SQS, cutting costs by 40% and runs from 25 to 8 minutes", "10, Python"),
    ],
)
def test_a_line_that_lost_a_detail_is_rejected(text: str, expected: str) -> None:
    reason = lost(text)

    assert reason is not None
    assert reason.startswith(expected)
