from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from copilot.cli import app
from copilot.db import models
from copilot.domain import FactSource
from copilot.facts.ingest import (
    ImportPlan,
    apply_import,
    pending_role_texts,
    pending_variants,
    plan_import,
)
from copilot.facts.profile_file import ProfileFileError, load_profile_file, read_base_cv
from copilot.facts.review import describe_import

pytestmark = pytest.mark.integration

SAMPLE = Path(__file__).parents[2] / "data" / "sample" / "profile.toml"
FIRST, LATER = datetime(2026, 1, 15, tzinfo=UTC), datetime(2026, 2, 1, tzinfo=UTC)

FACT = """
[[facts]]
key = "orders-latency"
kind = "achievement"
language = "en"
organization = "Acme Robotics"
title = "Backend Engineer"
start_date = "2022-03"
summary = "Contributed to the orders API"
technologies = ["Postgres"]

[[facts.variants]]
language = "en"
angle = "any"
text = "Contributed to the orders API."

[[facts.variants]]
language = "es"
angle = "any"
text = "Contribuí a la API de pedidos."
"""


SUMMARY = """
[[summaries]]
role = "backend"
language = "en"
text = "Backend engineer who contributed to an orders API."
facts = ["orders-latency"]
"""


def plan(session: Session, tmp_path: Path, content: str) -> ImportPlan:
    path = tmp_path / "profile.toml"
    path.write_text(content, encoding="utf-8")
    file = load_profile_file(path)
    return plan_import(session, file, [read_base_cv(entry, path) for entry in file.base_cvs])


def ingest(
    session: Session, tmp_path: Path, content: str, now: datetime = FIRST
) -> list[models.Fact]:
    """Import and return the facts of the file, as they are stored."""
    imported = plan(session, tmp_path, content)
    apply_import(session, imported, now=now)
    session.expire_all()
    return [session.get_one(models.Fact, fact.entry.id) for fact in imported.facts]


def approve_all(session: Session, fact: models.Fact) -> None:
    for variant in fact.variants:
        variant.approved_at = FIRST
    session.flush()


def test_importing_the_sample_twice_changes_nothing(session: Session) -> None:
    file = load_profile_file(SAMPLE)
    base_cvs = [read_base_cv(entry, SAMPLE) for entry in file.base_cvs]
    apply_import(session, plan_import(session, file, base_cvs), now=FIRST)
    session.expire_all()

    again = plan_import(session, file, base_cvs)

    assert again.is_empty
    assert session.scalar(select(func.count()).select_from(models.Fact)) == len(file.facts)
    assert set(session.scalars(select(models.Fact.verified_at))) == {FIRST}
    assert set(session.scalars(select(models.Fact.source))) == {FactSource.IMPORT}
    assert len(pending_variants(session, again)) == sum(len(f.variants) for f in file.facts)
    assert len(pending_role_texts(session, again)) == len(file.role_texts) > 0


def test_edited_fact_is_updated_and_its_variants_need_approval_again(
    session: Session, tmp_path: Path
) -> None:
    [fact] = ingest(session, tmp_path, FACT)
    approve_all(session, fact)
    fact.embedding = [1.0] + [0.0] * 1023
    session.flush()
    edited = FACT.replace('"Contributed to the orders API"', '"Maintained the orders API"')

    review = "\n".join(describe_import(plan(session, tmp_path, edited)))
    [updated] = ingest(session, tmp_path, edited, now=LATER)

    assert "summary: Contributed to the orders API -> Maintained the orders API" in review
    assert "variant [en/any] loses its approval" in review
    assert updated.id == fact.id
    assert updated.summary == "Maintained the orders API"
    assert updated.verified_at == LATER
    assert updated.embedding is None
    assert [variant.approved_at for variant in updated.variants] == [None, None]


def test_edited_variant_loses_only_its_own_approval(session: Session, tmp_path: Path) -> None:
    [fact] = ingest(session, tmp_path, FACT)
    approve_all(session, fact)

    [updated] = ingest(session, tmp_path, FACT.replace("Contribuí", "Ayudé"), now=LATER)

    approvals = {variant.language: variant.approved_at for variant in updated.variants}
    assert approvals == {"en": FIRST, "es": None}
    assert updated.verified_at == FIRST


def test_new_evidence_keeps_the_approvals(session: Session, tmp_path: Path) -> None:
    [fact] = ingest(session, tmp_path, FACT)
    approve_all(session, fact)
    evidence = 'evidence = [{ kind = "document", reference = "Letter" }]\n\n[[facts.variants]]'

    [updated] = ingest(session, tmp_path, FACT.replace("[[facts.variants]]", evidence, 1), LATER)

    assert len(updated.evidence) == 1
    assert [variant.approved_at for variant in updated.variants] == [FIRST, FIRST]


def test_a_highlight_is_saved_without_ending_an_approval(session: Session, tmp_path: Path) -> None:
    [fact] = ingest(session, tmp_path, FACT)
    approve_all(session, fact)
    marked = FACT.replace("[[facts.variants]]", "highlight = true\n\n[[facts.variants]]", 1)

    [updated] = ingest(session, tmp_path, marked, LATER)

    assert updated.highlight
    assert updated.verified_at == FIRST
    assert [variant.approved_at for variant in updated.variants] == [FIRST, FIRST]
    assert plan(session, tmp_path, marked).is_empty
    [removed] = ingest(session, tmp_path, FACT, LATER)
    assert not removed.highlight


def test_variant_removed_from_the_file_is_kept_without_approval(
    session: Session, tmp_path: Path
) -> None:
    [fact] = ingest(session, tmp_path, FACT)
    approve_all(session, fact)
    without_spanish = FACT[: FACT.rindex("[[facts.variants]]")]

    [updated] = ingest(session, tmp_path, without_spanish)

    approvals = {variant.language: variant.approved_at for variant in updated.variants}
    assert approvals == {"en": FIRST, "es": None}
    assert plan(session, tmp_path, without_spanish).is_empty


def ingest_summary(session: Session, tmp_path: Path) -> models.RoleText:
    ingest(session, tmp_path, FACT + SUMMARY)
    summary = session.scalars(select(models.RoleText)).one()
    summary.approved_at = FIRST
    session.flush()
    return summary


def test_summary_is_stored_with_its_facts(session: Session, tmp_path: Path) -> None:
    review = "\n".join(describe_import(plan(session, tmp_path, FACT + SUMMARY)))
    summary = ingest_summary(session, tmp_path)

    assert "NEW summary [backend/en]" in review
    assert "facts: orders-latency" in review
    assert summary.text == "Backend engineer who contributed to an orders API."
    assert [fact.title for fact in summary.facts] == ["Backend Engineer"]
    assert plan(session, tmp_path, FACT + SUMMARY).is_empty


def test_edited_summary_loses_its_approval(session: Session, tmp_path: Path) -> None:
    summary = ingest_summary(session, tmp_path)
    # A small file can hold only the summary, because its fact is already stored.
    edited = SUMMARY.replace("an orders API", "the orders API")

    imported = plan(session, tmp_path, edited)
    review = "\n".join(describe_import(imported))
    apply_import(session, imported, now=LATER)

    assert "before: Backend engineer who contributed to an orders API." in review
    assert "summary [backend/en] loses its approval" in review
    assert summary.text.endswith("the orders API.")
    assert summary.approved_at is None


def test_summary_on_other_facts_loses_its_approval(session: Session, tmp_path: Path) -> None:
    summary = ingest_summary(session, tmp_path)
    other = FACT.replace("orders-latency", "billing").replace("orders API", "billing API")
    moved = SUMMARY.replace("orders-latency", "billing")

    [_, fact] = ingest(session, tmp_path, FACT + other + moved, now=LATER)

    assert summary.facts == [fact]
    assert summary.approved_at is None


def test_editing_a_fact_ends_the_approval_of_the_summaries_that_rest_on_it(
    session: Session, tmp_path: Path
) -> None:
    summary = ingest_summary(session, tmp_path)
    evidence = 'evidence = [{ kind = "document", reference = "Letter" }]\n\n[[facts.variants]]'
    ingest(session, tmp_path, FACT.replace("[[facts.variants]]", evidence, 1), LATER)
    assert summary.approved_at == FIRST

    # The summary is not in this file, and it still has to be read again.
    edited = plan(session, tmp_path, FACT.replace('"Contributed to', '"Maintained'))
    review = "\n".join(describe_import(edited))
    apply_import(session, edited, now=LATER)

    assert "summary [backend/en] loses its approval" in review
    assert summary.approved_at is None
    assert pending_role_texts(session, edited) == [summary]


def test_a_headline_and_a_summary_of_a_role_are_two_texts(session: Session, tmp_path: Path) -> None:
    headline = SUMMARY.replace("[[summaries]]", "[[headlines]]")
    ingest(session, tmp_path, FACT + SUMMARY + headline)
    texts = session.scalars(select(models.RoleText).order_by(models.RoleText.section)).all()
    for text in texts:
        text.approved_at = FIRST
    session.flush()

    # Editing a fact ends the approval of both.
    edited = plan(session, tmp_path, FACT.replace('"Contributed to', '"Maintained'))
    review = "\n".join(describe_import(edited))

    assert [text.section for text in texts] == ["headline", "summary"]
    assert "headline [backend/en] loses its approval" in review
    assert "summary [backend/en] loses its approval" in review


def test_summary_of_an_unknown_fact_is_rejected(session: Session, tmp_path: Path) -> None:
    with pytest.raises(ProfileFileError, match="backend/en: there is no fact with the key orders"):
        plan(session, tmp_path, SUMMARY)


def test_a_small_file_adds_a_course_and_leaves_the_rest(session: Session, tmp_path: Path) -> None:
    [fact] = ingest(session, tmp_path, FACT)
    course = """
    [[facts]]
    key = "course-sql"
    kind = "course"
    language = "en"
    title = "Advanced SQL"
    end_date = 2025
    summary = "Advanced SQL course"
    technologies = ["postgres"]
    """

    [added] = ingest(session, tmp_path, course, now=LATER)

    assert added.verified_at == LATER
    assert added.technologies == fact.technologies
    assert fact.verified_at == FIRST


@pytest.mark.parametrize("extra", ["", FACT], ids=["renamed key", "same file"])
def test_same_fact_under_another_key_is_rejected(
    session: Session, tmp_path: Path, extra: str
) -> None:
    ingest(session, tmp_path, FACT)

    with pytest.raises(ProfileFileError, match="fact latency repeats"):
        plan(session, tmp_path, extra + FACT.replace("orders-latency", "latency"))


def test_technology_that_becomes_an_alias_is_merged(session: Session, tmp_path: Path) -> None:
    ingest(session, tmp_path, FACT)
    catalog = 'technologies = [{ name = "PostgreSQL", aliases = ["Postgres"] }]\n'

    apply_import(session, plan(session, tmp_path, catalog), now=LATER)
    session.expire_all()
    [fact] = ingest(session, tmp_path, catalog + FACT, now=LATER)

    assert [technology.name for technology in fact.technologies] == ["PostgreSQL"]
    assert session.scalars(select(models.Technology.name)).all() == ["PostgreSQL"]
    assert fact.verified_at == FIRST


def test_new_base_cv_replaces_the_active_one_and_can_come_back(
    session: Session, tmp_path: Path
) -> None:
    content = '[[base_cvs]]\nlanguage = "en"\npath = "cv.md"\n'
    for markdown in ("# First", "# Second", "# First"):
        (tmp_path / "cv.md").write_text(markdown, encoding="utf-8")
        apply_import(session, plan(session, tmp_path, content), now=FIRST)
        active = select(models.BaseCV.markdown).where(models.BaseCV.is_active)
        assert session.scalars(active).all() == [markdown]

    assert session.scalar(select(func.count()).select_from(models.BaseCV)) == 2


def test_profile_is_updated_in_place(session: Session, tmp_path: Path) -> None:
    profile = '[profile]\nfull_name = "Ada Example"\nemail = "ada@example.com"\n'
    apply_import(session, plan(session, tmp_path, profile), now=FIRST)
    moved = profile + 'location = "Springfield"\n'
    apply_import(session, plan(session, tmp_path, moved), now=LATER)

    assert session.scalars(select(models.Profile)).one().location == "Springfield"
    assert plan(session, tmp_path, moved).is_empty


def test_command_saves_only_after_the_maintainer_confirms(cli_database: Engine) -> None:
    runner = CliRunner()
    args = ["ingest-facts", str(SAMPLE)]

    def stored() -> int:
        with Session(cli_database) as session:
            return session.scalar(select(func.count()).select_from(models.Fact)) or 0

    declined = runner.invoke(app, args, input="n\n")
    assert declined.exit_code == 1
    assert "NEW achievement [en] acme-orders-latency" in declined.output
    assert "Nothing was saved." in declined.output
    assert stored() == 0

    confirmed = runner.invoke(app, args, input="y\n")
    assert confirmed.exit_code == 0
    assert "variants need your approval" in confirmed.output
    assert "5 headlines need your approval (copilot approve-headline <id>)" in confirmed.output
    assert "5 summaries need your approval (copilot approve-summary <id>)" in confirmed.output
    assert stored() == 13

    repeated = runner.invoke(app, args)
    assert repeated.exit_code == 0
    assert "13 facts already imported, without changes" in repeated.output
    assert "Is all of this true?" not in repeated.output


def test_command_reports_a_bad_file(cli_database: Engine, tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["ingest-facts", str(tmp_path / "missing.toml")])

    assert result.exit_code == 1
    assert "Error: cannot read" in result.stderr


def test_the_group_of_a_technology_is_stored_and_can_change(
    session: Session, tmp_path: Path
) -> None:
    catalog = 'technologies = [{ name = "PostgreSQL", aliases = ["Postgres"] }]\n'
    [fact] = ingest(session, tmp_path, catalog + FACT)
    chosen = catalog.replace("] }]", '], category = "databases" }]')

    changed = plan(session, tmp_path, chosen + FACT)
    review = "\n".join(describe_import(changed))
    apply_import(session, changed, now=LATER)
    session.expire_all()

    assert "CHANGED technology PostgreSQL (also Postgres) [databases]" in review
    assert session.scalars(select(models.Technology.category)).all() == ["databases"]
    # Only the group changed: the fact says the same as when it was confirmed.
    assert fact.verified_at == FIRST
