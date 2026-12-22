"""Find the dates written in a CV line, in English or Spanish.

Only complete dates are recognized: a year, a month with its year, or a full date. Anything else
("Mar - Jun 2022", "15/03/2022") leaves a loose word or number behind, and the other checks reject
it. That is on purpose: an unreadable date must fail, not pass unnoticed.
"""

import re
from dataclasses import dataclass

from copilot.domain import DatePrecision
from copilot.validation.names import blank

_MONTH_NAMES = (
    ("january", "jan", "enero", "ene"),
    ("february", "feb", "febrero"),
    ("march", "mar", "marzo"),
    ("april", "apr", "abril", "abr"),
    ("may", "mayo"),
    ("june", "jun", "junio"),
    ("july", "jul", "julio"),
    ("august", "aug", "agosto", "ago"),
    ("september", "sept", "sep", "septiembre"),
    ("october", "oct", "octubre"),
    ("november", "nov", "noviembre"),
    ("december", "dec", "diciembre", "dic"),
)
_MONTHS = {name: number for number, names in enumerate(_MONTH_NAMES, 1) for name in names}

_MONTH = rf"(?P<month_name>{'|'.join(sorted(_MONTHS, key=len, reverse=True))})\b\.?"
_DAY = r"(?P<day>0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?"
_OF = r"(?:\s+(?:de|del|of))?\s+"
_START = r"(?<![\w.,$€£])"
# "2000 ms" does read as a year; "$2000", "2000%", "2000+" and "2,000" do not.
_YEAR = r"(?P<year>(?:19|20)\d{2})(?![\w%+]|[.,]\d)"

# From the most to the least specific: each one only sees what the previous ones left.
_PATTERNS = tuple(
    re.compile(_START + pattern, re.IGNORECASE)
    for pattern in (
        rf"{_DAY}{_OF}{_MONTH},?{_OF}{_YEAR}",
        rf"{_MONTH}\s+{_DAY},?\s+{_YEAR}",
        rf"{_MONTH},?{_OF}{_YEAR}",
        r"(?P<year>(?:19|20)\d{2})-(?P<month>0[1-9]|1[0-2])(?:-(?P<day>0[1-9]|[12]\d|3[01]))?(?![\w-])",
        rf"(?<!/)(?P<month>0?[1-9]|1[0-2])/{_YEAR}",
        _YEAR,
    )
)

_RANGE = re.compile(r"\s*(?:[-–—]|\b(?:to|until|through|a|al|hasta)\b)\s*", re.IGNORECASE)  # noqa: RUF001
_ONGOING = re.compile(
    _RANGE.pattern + r"(?:(?:the|la|el)\s+)?"
    r"(?:present|presente|current|now|today|actualidad|actual|hoy)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DateMention:
    """A date as the line shows it. `month` and `day` are None when they are not written."""

    start: int
    end: int
    year: int
    month: int | None = None
    day: int | None = None

    @property
    def precision(self) -> DatePrecision:
        if self.day is not None:
            return DatePrecision.DAY
        return DatePrecision.YEAR if self.month is None else DatePrecision.MONTH


@dataclass(frozen=True)
class Period:
    """A single date, a range of two dates, or a range that is still open ("2022 - Present")."""

    start: int
    end: int
    first: DateMention
    last: DateMention | None = None
    ongoing: bool = False


def find_dates(text: str) -> tuple[DateMention, ...]:
    mentions = []
    for pattern in _PATTERNS:
        for match in pattern.finditer(text):
            parts = match.groupdict()
            month_name, month, day = (parts.get(key) for key in ("month_name", "month", "day"))
            mentions.append(
                DateMention(
                    start=match.start(),
                    end=match.end(),
                    year=int(parts["year"]),
                    month=_MONTHS[month_name.lower()] if month_name else int(month or 0) or None,
                    day=int(day) if day else None,
                )
            )
        text = blank(text, ((m.start, m.end) for m in mentions))
    return tuple(sorted(mentions, key=lambda mention: mention.start))


def find_periods(text: str) -> tuple[Period, ...]:
    """Group the dates of a line, so that a range can be checked as a whole."""
    periods = []
    pending = list(find_dates(text))
    while pending:
        first = pending.pop(0)
        if ongoing := _ONGOING.match(text, first.end):
            periods.append(Period(first.start, ongoing.end(), first, ongoing=True))
        elif pending and _RANGE.fullmatch(text, first.end, pending[0].start):
            last = pending.pop(0)
            periods.append(Period(first.start, last.end, first, last))
        else:
            periods.append(Period(first.start, first.end, first))
    return tuple(periods)
