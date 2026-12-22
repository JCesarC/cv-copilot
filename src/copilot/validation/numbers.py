"""Rule 2: every number in a line must match a metric of the facts it cites."""

import re
from collections.abc import Sequence

from copilot.domain import DraftLine, DurationUnit, FactInput, Rejection
from copilot.validation.dates import find_dates
from copilot.validation.names import blank, cited_names, find_names

CURRENCIES = {"$": "USD", "US$": "USD", "€": "EUR", "£": "GBP"}
"""Symbols before a number, with the currency code that `Metric.unit` uses."""

MULTIPLIERS = {"k": 1_000, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}
"""Suffixes glued to a number, as in "10k" or "$1.2M"."""

DURATION_UNITS = {
    "ms": DurationUnit.MILLISECOND,
    "millisecond": DurationUnit.MILLISECOND,
    "milliseconds": DurationUnit.MILLISECOND,
    "s": DurationUnit.SECOND,
    "second": DurationUnit.SECOND,
    "seconds": DurationUnit.SECOND,
    "minute": DurationUnit.MINUTE,
    "minutes": DurationUnit.MINUTE,
    "hour": DurationUnit.HOUR,
    "hours": DurationUnit.HOUR,
    "day": DurationUnit.DAY,
    "days": DurationUnit.DAY,
    "week": DurationUnit.WEEK,
    "weeks": DurationUnit.WEEK,
    "month": DurationUnit.MONTH,
    "months": DurationUnit.MONTH,
    "year": DurationUnit.YEAR,
    "years": DurationUnit.YEAR,
    "milisegundo": DurationUnit.MILLISECOND,
    "milisegundos": DurationUnit.MILLISECOND,
    "segundo": DurationUnit.SECOND,
    "segundos": DurationUnit.SECOND,
    "minuto": DurationUnit.MINUTE,
    "minutos": DurationUnit.MINUTE,
    "hora": DurationUnit.HOUR,
    "horas": DurationUnit.HOUR,
    "día": DurationUnit.DAY,
    "días": DurationUnit.DAY,
    "semana": DurationUnit.WEEK,
    "semanas": DurationUnit.WEEK,
    "mes": DurationUnit.MONTH,
    "meses": DurationUnit.MONTH,
    "año": DurationUnit.YEAR,
    "años": DurationUnit.YEAR,
}
"""Words after a number that make it a duration."""

_SHARED_UNIT = re.compile(
    r"(?<![\w.,])(\d[\d.,]*)(\s*(?:\b(?:to|and|a|y)\b|[-–])\s*)"  # noqa: RUF001
    rf"(?=\d[\d.,]*\s*(%|(?:{'|'.join(DURATION_UNITS)})\b))"
)


def text_to_scan(line: DraftLine, facts: Sequence[FactInput]) -> str:
    """The text of the line without the digits that are not metrics.

    Names of the cited facts ("HTTP/2", "3M") and dates (rule 4 checks them) become spaces. A unit
    shared by two numbers is written on both: "25 to 8 minutes" becomes "25 minutes to 8 minutes".
    """
    text = blank(line.text, find_names(line.text, cited_names(facts)))
    text = blank(text, ((date.start, date.end) for date in find_dates(text)))
    return _SHARED_UNIT.sub(r"\1 \3\2", text)


def check_numbers(line: DraftLine, facts: Sequence[FactInput]) -> Rejection | None:
    """Reject the line if it shows a number that no metric of `facts` supports.

    `facts` are only the facts that the line cites: `validate_line` has already resolved them.

    Exercise for the maintainer. Suggested steps:

    1. Extract the numbers of `text_to_scan(line, facts)` with a regular expression. A digit glued
       to a letter before it is part of a name ("S3", "EC2"). A letter after it is not: "200ms",
       "10k" and "3x" are numbers.
    2. Normalize each one to an exact `Decimal` (never `float`): drop the thousands separators and
       apply `MULTIPLIERS`.
    3. Decide what it measures: `%` is a percentage, a currency symbol is an amount, a word of
       `DURATION_UNITS` is a duration, and anything else is a count.
    4. Compare it with the metrics of `facts`. Kind and value must match. So must the unit of
       amounts and durations. The unit of a count is free text, so leave it to the judge (rule 5).
    5. Return None if every number has a match. Otherwise return one `Rejection` with
       `LineRule.NUMBERS` and a reason that quotes every unsupported number as it is written: the
       drafting step reads it to fix the line.

    When in doubt, reject: a rejected line is drafted again, an invented number reaches a company.
    """
    raise NotImplementedError("exercise: implement check_numbers")
