"""Rule 2: every number in a line must match a metric of the facts it cites.

A number is compared together with what it measures: "40%", "40 ms", "$40" and "40 services" are
four different claims. Whatever cannot be read with certainty is reported as unsupported.
"""

import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal

from copilot.domain import (
    DraftLine,
    DurationUnit,
    FactInput,
    LineRule,
    Metric,
    MetricKind,
    Rejection,
)
from copilot.validation.dates import find_dates
from copilot.validation.names import blank, cited_names, find_names

_CURRENCIES = {
    "$": "USD",
    "US$": "USD",
    "MX$": "MXN",
    "€": "EUR",
    "£": "GBP",
    "USD": "USD",
    "MXN": "MXN",
    "EUR": "EUR",
    "GBP": "GBP",
    "dollars": "USD",
    "dólares": "USD",
    "pesos": "MXN",
    "euros": "EUR",
}
"""A bare "$" means US dollars. For another currency the line has to say it: "$1,200 MXN"."""

_MULTIPLIERS = {
    "k": 1_000,
    "K": 1_000,
    "M": 1_000_000,
    "B": 1_000_000_000,
    "thousand": 1_000,
    "mil": 1_000,
    "million": 1_000_000,
    "millón": 1_000_000,
    "millones": 1_000_000,
    "billion": 1_000_000_000,
}

_DURATION_UNITS = {
    "ms": DurationUnit.MILLISECOND,
    "millisecond": DurationUnit.MILLISECOND,
    "milliseconds": DurationUnit.MILLISECOND,
    "s": DurationUnit.SECOND,
    "sec": DurationUnit.SECOND,
    "second": DurationUnit.SECOND,
    "seconds": DurationUnit.SECOND,
    "min": DurationUnit.MINUTE,
    "minute": DurationUnit.MINUTE,
    "minutes": DurationUnit.MINUTE,
    "h": DurationUnit.HOUR,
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
_SHARED_UNIT = re.compile(
    r"(?<![\w.,])(\d[\d.,]*)(\s*(?:\b(?:to|and|a|y)\b|[-–])\s*)"  # noqa: RUF001
    rf"(?=\d[\d.,]*\s*(%|(?:{'|'.join(_DURATION_UNITS)})\b))"
)


def _any_of(words: Iterable[str]) -> str:
    return "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True))


_LETTER = r"[^\W\d_]"
_TOKEN = re.compile(
    rf"(?<!\w)(?:(?P<before>{_any_of(_CURRENCIES)})\s?)?(?P<digits>[.,]?\d[\d.,⁄]*|[¼½¾⅓⅔]+)"  # noqa: RUF001
    # A digit after a letter belongs to a name: "S3", "p95". Rule 4 checks those.
    rf"|(?<!\w){_LETTER}+\d\w*(?:\.\d+)*"
)
_WELL_FORMED = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
_MULTIPLIER = re.compile(
    rf"(?P<word>[kKMB])(?!{_LETTER})|\s(?P<long>{_any_of(w for w in _MULTIPLIERS if len(w) > 1)})\b"
)
_PERCENT = re.compile(r"\s?%|\s(?:percent|per cent|por ciento)\b", re.IGNORECASE)
_CURRENCY_AFTER = re.compile(rf"\s?(?P<word>{_any_of(_CURRENCIES)})(?!\w)")
_DURATION = re.compile(rf"[\s-]?(?P<word>{_any_of(_DURATION_UNITS)})\b", re.IGNORECASE)
_RATIO = re.compile(r"\s?(?:x|×|times|veces)(?!\w)|-?fold\b", re.IGNORECASE)  # noqa: RUF001
_GLUED_UNIT = re.compile(r"[^\W\d]+")


@dataclass(frozen=True)
class _Number:
    written: str
    kind: MetricKind
    value: Decimal | None
    """None if the digits cannot be read, as in "1,20,0"."""
    unit: str | None = None

    def matches(self, metric: Metric) -> bool:
        if self.kind is not metric.kind or self.value != metric.value:
            return False
        if self.kind is MetricKind.COUNT and self.unit is None:
            # What is counted is free text ("12 services"), so comparing it is for the judge.
            return True
        return (self.unit or "").casefold() == (metric.unit or "").casefold()


def check_numbers(line: DraftLine, facts: Sequence[FactInput]) -> Rejection | None:
    """Reject the line if it shows a number that no metric of `facts` supports.

    `facts` are only the facts that the line cites: `validate_line` has already resolved them.
    """
    metrics = [metric for fact in facts for metric in fact.metrics]
    unsupported = [
        number.written
        for number in _find_numbers(_text_to_scan(line, facts))
        if not any(number.matches(metric) for metric in metrics)
    ]
    if not unsupported:
        return None
    return Rejection(
        rule=LineRule.NUMBERS,
        reason=f"numbers that no metric of the cited facts supports: {'; '.join(unsupported)}",
    )


def missing_numbers(line: DraftLine, source: str, facts: Sequence[FactInput]) -> list[str]:
    """The numbers of `source`, as they are written there, that the line does not have."""

    def read(text: str) -> dict[tuple[object, ...], str]:
        scanned = _text_to_scan(line.model_copy(update={"text": text}), facts)
        return {(n.kind, n.value, n.unit): n.written for n in _find_numbers(scanned)}

    kept = read(line.text)
    return [written for number, written in read(source).items() if number not in kept]


def _text_to_scan(line: DraftLine, facts: Sequence[FactInput]) -> str:
    """The text of the line without the digits that are not metrics.

    Names of the cited facts ("HTTP/2", "3M") and dates (rule 4 checks them) become spaces. A unit
    shared by two numbers is written on both: "25 to 8 minutes" becomes "25 minutes to 8 minutes".
    """
    text = blank(line.text, find_names(line.text, cited_names(facts)))
    text = blank(text, ((date.start, date.end) for date in find_dates(text)))
    return _SHARED_UNIT.sub(r"\1 \3\2", text)


def _find_numbers(text: str) -> Iterator[_Number]:
    for token in _TOKEN.finditer(text):
        if token["digits"] is None:
            continue
        # The punctuation of the sentence is not part of the number.
        digits = token["digits"].rstrip(".,")
        end = token.start("digits") + len(digits)
        value = Decimal(digits.replace(",", "")) if _WELL_FORMED.fullmatch(digits) else None
        if multiplier := _MULTIPLIER.match(text, end):
            end = multiplier.end()
            if value is not None:
                value *= _MULTIPLIERS[multiplier["word"] or multiplier["long"]]

        kind, unit, end = _what_it_measures(text, end, token["before"])
        yield _Number(text[token.start() : end], kind, value, unit)


def _what_it_measures(
    text: str, end: int, currency_before: str | None
) -> tuple[MetricKind, str | None, int]:
    """The kind and unit of the number that ends at `end`, and where its unit ends."""
    if percent := _PERCENT.match(text, end):
        return MetricKind.PERCENTAGE, None, percent.end()
    if currency := _CURRENCY_AFTER.match(text, end):
        # In "$1,200 MXN" the code says which dollar sign it is.
        return MetricKind.AMOUNT, _CURRENCIES[currency["word"]], currency.end()
    if currency_before:
        return MetricKind.AMOUNT, _CURRENCIES[currency_before], end
    if duration := _DURATION.match(text, end):
        return MetricKind.DURATION, _DURATION_UNITS[duration["word"].lower()], duration.end()
    if ratio := _RATIO.match(text, end):
        return MetricKind.COUNT, "x", ratio.end()
    if glued := _GLUED_UNIT.match(text, end):
        # "200MB" says what it measures, so a metric without that unit does not match.
        return MetricKind.COUNT, glued.group(), glued.end()
    return MetricKind.COUNT, None, end
