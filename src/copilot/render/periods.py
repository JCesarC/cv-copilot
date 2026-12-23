"""Write the dates of a fact, never with more precision than the fact has."""

from datetime import date

from copilot.domain import DatePrecision, Fact, FactKind, Language

_MONTHS = {
    Language.EN: (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ),
    Language.ES: (
        "enero",
        "febrero",
        "marzo",
        "abril",
        "mayo",
        "junio",
        "julio",
        "agosto",
        "septiembre",
        "octubre",
        "noviembre",
        "diciembre",
    ),
}
_PRESENT = {Language.EN: "Present", Language.ES: "actualidad"}
_IN_PROGRESS = {Language.EN: "In progress", Language.ES: "En curso"}
_VALID_UNTIL = {Language.EN: "valid until", Language.ES: "válida hasta"}


def format_period(fact: Fact, language: Language) -> str | None:
    """The dates to print next to a fact, or None if its kind has no dates."""

    def write(value: date) -> str:
        # A CV shows months at most, even when the day is known.
        if fact.date_precision is DatePrecision.YEAR:
            return str(value.year)
        month = _MONTHS[language][value.month - 1]
        separator = " de " if language is Language.ES else " "
        return f"{month}{separator}{value.year}"

    if fact.kind is FactKind.SPOKEN_LANGUAGE:
        return None
    if fact.end_date is None:
        if fact.start_date is None:
            return _IN_PROGRESS[language]
        return f"{write(fact.start_date)} – {_PRESENT[language]}"  # noqa: RUF001
    end = write(fact.end_date)
    if fact.kind is FactKind.CERTIFICATION:
        # Always shown: an expired certification must not read as a current one.
        return (
            f"{end}, {_VALID_UNTIL[language]} {write(fact.expires_on)}" if fact.expires_on else end
        )
    if fact.start_date is None or write(fact.start_date) == end:
        return end
    return f"{write(fact.start_date)} – {end}"  # noqa: RUF001
