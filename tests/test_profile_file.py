from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from copilot.domain import DatePrecision, Language, Section, Technology
from copilot.facts.profile_file import (
    BaseCVEntry,
    ProfileFile,
    ProfileFileError,
    load_profile_file,
    read_base_cv,
)
from copilot.facts.technologies import TechnologyCatalog

SAMPLE = Path(__file__).parents[1] / "data" / "sample"

WORK = """
[[facts]]
key = "orders-latency"
kind = "achievement"
language = "en"
organization = "Acme Robotics"
start_date = "2022-03"
summary = "Reduced the latency of the orders API"
"""


def load(tmp_path: Path, content: str) -> ProfileFile:
    path = tmp_path / "profile.toml"
    path.write_text(content, encoding="utf-8")
    return load_profile_file(path)


def test_sample_profile_and_its_base_cv_are_valid() -> None:
    path = SAMPLE / "profile.toml"
    file = load_profile_file(path)

    assert file.profile is not None
    assert file.profile.email.endswith("@example.com")
    assert [read_base_cv(entry, path).language for entry in file.base_cvs] == [Language.EN]
    assert all(entry.variants for entry in file.facts)


@pytest.mark.parametrize(
    ("dates", "start", "end", "precision"),
    [
        ("start_date = 2022", date(2022, 1, 1), None, DatePrecision.YEAR),
        ('start_date = "2022"', date(2022, 1, 1), None, DatePrecision.YEAR),
        ('start_date = "2022-03"', date(2022, 3, 1), None, DatePrecision.MONTH),
        ("start_date = 2022-03-15", date(2022, 3, 15), None, DatePrecision.DAY),
        (
            'start_date = 2022-03-15\nend_date = "2024-06"',
            date(2022, 3, 1),
            date(2024, 6, 1),
            DatePrecision.MONTH,
        ),
        (
            'start_date = "2022-03"\nend_date = 2022',
            date(2022, 1, 1),
            date(2022, 1, 1),
            DatePrecision.YEAR,
        ),
    ],
)
def test_a_fact_is_as_precise_as_its_least_precise_date(
    tmp_path: Path, dates: str, start: date, end: date | None, precision: DatePrecision
) -> None:
    file = load(tmp_path, WORK.replace('start_date = "2022-03"', dates))

    fact = file.facts[0].to_fact(())

    assert (fact.start_date, fact.end_date, fact.date_precision) == (start, end, precision)


SUMMARY = """
[[summaries]]
role = "backend"
language = "en"
text = "Backend engineer."
facts = ["orders-latency"]
"""


def test_a_summary_keeps_its_id_when_its_text_or_facts_change(tmp_path: Path) -> None:
    [first] = load(tmp_path, SUMMARY).summaries
    edited = SUMMARY.replace("Backend engineer.", "Engineer.").replace("orders-", "billing-")
    [second] = load(tmp_path, edited).summaries
    [spanish] = load(tmp_path, SUMMARY.replace('"en"', '"es"')).summaries

    assert first.id(Section.SUMMARY) == second.id(Section.SUMMARY) != spanish.id(Section.SUMMARY)
    assert (
        first.to_role_text(Section.SUMMARY).fact_ids
        != second.to_role_text(Section.SUMMARY).fact_ids
    )


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (SUMMARY * 2, "repeated summary: backend/en"),
        (SUMMARY.replace('["orders-latency"]', "[]"), "summaries.0.facts"),
        (SUMMARY.replace('"backend"', '"any"'), "summaries.0.role"),
    ],
    ids=["same role and language", "without facts", "unknown role"],
)
def test_bad_summary_is_rejected(tmp_path: Path, content: str, message: str) -> None:
    with pytest.raises(ProfileFileError, match=message):
        load(tmp_path, content)


def test_metrics_keep_their_exact_decimals_and_wrapped_text_becomes_one_line(
    tmp_path: Path,
) -> None:
    metrics = 'metrics = [{ kind = "percentage", value = 99.90, label = "uptime" }]\n'
    context = 'context = """\n  First line\n  second line.\n"""\n'

    fact = load(tmp_path, WORK + metrics + context).facts[0].to_fact(())

    assert str(fact.metrics[0].value) == str(Decimal("99.90"))
    assert fact.context == "First line second line."


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (WORK + 'sumary = "typo"', "fact orders-latency, sumary: Extra inputs"),
        (WORK.replace('"2022-03"', '"March 2022"'), "fact orders-latency, start_date: write the"),
        (WORK.replace('"2022-03"', '"2022-13"'), "fact orders-latency, start_date: month must be"),
        (WORK.replace('start_date = "2022-03"', ""), "fact orders-latency: work needs a start"),
        (WORK.replace('key = "orders-latency"', ""), "fact number 1, key: Field required"),
        (WORK.replace("orders-latency", "Orders latency"), "fact Orders latency, key: String"),
        (WORK + WORK, "repeated fact key: orders-latency"),
        (
            WORK + '[[facts.variants]]\nlanguage = "en"\nangle = "any"\ntext = "Text"\n' * 2,
            "en/any",
        ),
        ("[[facts]", "cannot read"),
    ],
)
def test_error_says_where_the_problem_is(tmp_path: Path, content: str, message: str) -> None:
    with pytest.raises(ProfileFileError) as error:
        load(tmp_path, content)

    assert message in str(error.value)


@pytest.mark.parametrize("content", [None, b"", b"\xff\xfe"], ids=["missing", "empty", "binary"])
def test_unusable_base_cv_is_rejected(tmp_path: Path, content: bytes | None) -> None:
    if content is not None:
        (tmp_path / "cv.md").write_bytes(content)

    with pytest.raises(ProfileFileError, match=r"cv\.md"):
        read_base_cv(BaseCVEntry(language=Language.EN, path=Path("cv.md")), tmp_path / "x.toml")


def technology(name: str, *aliases: str) -> Technology:
    return Technology(name=name, aliases=aliases)


def test_technology_is_found_by_name_or_alias_ignoring_case() -> None:
    catalog = TechnologyCatalog([technology("PostgreSQL", "Postgres")], [])

    assert catalog.resolve("postgres").name == "PostgreSQL"
    assert catalog.resolve("Kafka") == catalog.resolve("kafka") == technology("Kafka")
    assert catalog.changes() == [technology("Kafka")]


@pytest.mark.parametrize(
    ("stored", "declared"),
    [
        ([], [technology("Go", "Lang"), technology("Rust", "lang")]),
        ([technology("PostgreSQL", "Postgres")], [technology("Postgres")]),
    ],
)
def test_term_cannot_belong_to_two_technologies(stored: list[Any], declared: list[Any]) -> None:
    with pytest.raises(ProfileFileError, match="ambiguous"):
        TechnologyCatalog(stored, declared)
