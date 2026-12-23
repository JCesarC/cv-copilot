from datetime import date
from typing import Any

import pytest
from cv_factories import ACME, fact

from copilot.domain import DatePrecision, FactKind, Language
from copilot.render.periods import format_period

YEAR = {"date_precision": DatePrecision.YEAR}
MONTH = {"date_precision": DatePrecision.MONTH}
DAY = {"date_precision": DatePrecision.DAY}
COURSE = {"title": "Building LLM Applications"}


@pytest.mark.parametrize(
    ("kind", "values", "english", "spanish"),
    [
        (
            FactKind.ACHIEVEMENT,
            ACME,
            "March 2022 – Present",  # noqa: RUF001
            "marzo de 2022 – actualidad",  # noqa: RUF001
        ),
        (
            FactKind.ACHIEVEMENT,
            {"start_date": date(2019, 1, 1), "end_date": date(2022, 1, 1)} | YEAR,
            "2019 – 2022",  # noqa: RUF001
            "2019 – 2022",  # noqa: RUF001
        ),
        (
            FactKind.RESPONSIBILITY,
            {"start_date": date(2022, 1, 1), "end_date": date(2022, 1, 1)} | YEAR,
            "2022",
            "2022",
        ),
        (
            FactKind.ACHIEVEMENT,
            {"start_date": date(2021, 1, 15), "end_date": date(2021, 8, 31)} | DAY,
            "January 2021 – August 2021",  # noqa: RUF001
            "enero de 2021 – agosto de 2021",  # noqa: RUF001
        ),
        (FactKind.COURSE, COURSE | {"end_date": date(2025, 1, 1)} | YEAR, "2025", "2025"),
        (
            FactKind.COURSE,
            COURSE | {"start_date": date(2025, 9, 1)} | MONTH,
            "September 2025 – Present",  # noqa: RUF001
            "septiembre de 2025 – actualidad",  # noqa: RUF001
        ),
        (FactKind.EDUCATION, {"title": "MSc"}, "In progress", "En curso"),
        (
            FactKind.CERTIFICATION,
            {"title": "Architect", "end_date": date(2024, 5, 1)} | MONTH,
            "May 2024",
            "mayo de 2024",
        ),
        (
            FactKind.CERTIFICATION,
            {"title": "Architect", "end_date": date(2021, 5, 1), "expires_on": date(2024, 5, 1)}
            | MONTH,
            "May 2021, valid until May 2024",
            "mayo de 2021, válida hasta mayo de 2024",
        ),
        (FactKind.SPOKEN_LANGUAGE, {"title": "English"}, None, None),
    ],
)
def test_period_shows_what_is_known_and_no_more(
    kind: FactKind, values: dict[str, Any], english: str | None, spanish: str | None
) -> None:
    dated = fact(kind, **values)

    assert format_period(dated, Language.EN) == english
    assert format_period(dated, Language.ES) == spanish
