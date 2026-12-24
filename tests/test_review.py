from pathlib import Path

import pytest

from copilot.facts.profile_file import load_profile_file
from copilot.facts.review import format_dates


@pytest.mark.parametrize(
    ("kind", "dates", "expected"),
    [
        ("achievement", 'start_date = "2022-03"', "2022-03 to present"),
        ("achievement", "start_date = 2020\nend_date = 2022-05-10", "2020 to 2022"),
        ("project", "start_date = 2024", "2024 to present"),
        ("education", "start_date = 2024", "since 2024, in progress"),
        ("course", "", "in progress"),
        ("course", "end_date = 2025", "2025"),
        ("certification", 'end_date = "2024-05"', "issued 2024-05"),
        (
            "certification",
            'end_date = "2024-05"\nexpires_on = "2027-05"',
            "issued 2024-05, expires 2027-05",
        ),
        ("spoken_language", "", ""),
    ],
)
def test_review_shows_what_a_missing_date_means(
    tmp_path: Path, kind: str, dates: str, expected: str
) -> None:
    path = tmp_path / "profile.toml"
    path.write_text(
        f'[[facts]]\nkey = "a"\nkind = "{kind}"\nlanguage = "en"\ntitle = "T"\nsummary = "S"\n'
        + dates,
        encoding="utf-8",
    )

    assert format_dates(load_profile_file(path).facts[0].to_fact(())) == expected
