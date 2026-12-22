import pytest

from copilot.validation.dates import find_dates, find_periods


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2022", (2022, None, None)),
        ("March 2022", (2022, 3, None)),
        ("Sept. 2022", (2022, 9, None)),
        ("marzo de 2022", (2022, 3, None)),
        ("March 5, 2022", (2022, 3, 5)),
        ("5th March 2022", (2022, 3, 5)),
        ("5 de marzo de 2022", (2022, 3, 5)),
        ("2022-03", (2022, 3, None)),
        ("2022-03-05", (2022, 3, 5)),
        ("03/2022", (2022, 3, None)),
    ],
)
def test_date_is_read_with_the_precision_it_shows(
    text: str, expected: tuple[int, int | None, int | None]
) -> None:
    (mention,) = find_dates(f"Issued {text}, Example Institute")

    assert (mention.year, mention.month, mention.day) == expected


@pytest.mark.parametrize(
    "text", ["2,000 users", "$2000", "2000%", "12000 users", "v2022", "1.2022"]
)
def test_number_that_only_looks_like_a_year_is_not_a_date(text: str) -> None:
    assert find_dates(text) == ()


@pytest.mark.parametrize("text", ["2019-2022", "2019 – 2022", "2019 to 2022", "2019 a 2022"])  # noqa: RUF001
def test_two_dates_joined_are_one_period(text: str) -> None:
    (period,) = find_periods(text)

    assert period.last is not None
    assert (period.first.year, period.last.year) == (2019, 2022)
    assert (period.start, period.end) == (0, len(text))


@pytest.mark.parametrize("text", ["Mar 2022 – Present", "2022 to now", "2022 a la actualidad"])  # noqa: RUF001
def test_open_period(text: str) -> None:
    (period,) = find_periods(text)

    assert period.ongoing
    assert period.end == len(text)


def test_separate_dates_are_separate_periods() -> None:
    assert len(find_periods("Certified in 2021, renewed in 2024")) == 2
