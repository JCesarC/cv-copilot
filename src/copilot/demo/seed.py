"""Load one fictional profile into the database of the demo:
`python -m copilot.demo.seed [profile]`.

It approves the texts of the profile without asking, which nothing else may do: only the maintainer
approves. So it takes no file, only the name of a profile from the fixed list, and it refuses a
database with contact details or a verified fact that are not in the sample, before it writes.
"""

import argparse
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.db.engine import create_database_engine
from copilot.demo.profiles import PROFILE_FILES, DemoProfile
from copilot.domain import Fact, FactVariant, RoleText
from copilot.facts import approval
from copilot.facts.ingest import apply_import, plan_import
from copilot.facts.profile_file import ProfileFile, load_profile_file, read_base_cv
from copilot.retrieval import LocalEmbedder
from copilot.retrieval.index import embed_pending
from copilot.validation import check_role_text, check_variant


class SeedRefused(RuntimeError):
    """The database holds something that is not the fictional profile."""


def seed(
    session: Session,
    *,
    now: datetime,
    profile: DemoProfile = DemoProfile.SENIOR_BACKEND,
) -> None:
    """Import the sample of the profile and approve its texts.

    Running it again changes nothing. No commit.
    """
    path = PROFILE_FILES[profile]
    file = load_profile_file(path)
    require_only(session, file)
    base_cvs = [read_base_cv(entry, path) for entry in file.base_cvs]
    apply_import(session, plan_import(session, file, base_cvs), now=now)
    session.flush()

    def yes(variant: FactVariant, fact: Fact) -> bool:
        return True

    def yes_to_text(role_text: RoleText, facts: Sequence[Fact]) -> bool:
        return True

    # Only the texts of the file, and only the ones that are waiting.
    for entry in file.facts:
        for variant in entry.variants:
            variant_id = entry.variant_id(variant)
            if session.get_one(models.FactVariant, variant_id).approved_at is None:
                approval.approve_variant(
                    session, variant_id, check=check_variant, confirm=yes, now=now
                )
    for section, text in file.role_texts:
        row = session.get_one(models.RoleText, text.id(section))
        if row.approved_at is None:
            approval.approve_role_text(
                session,
                row.id,
                section=section,
                check=check_role_text,
                confirm=yes_to_text,
                now=now,
            )


def require_only(session: Session, file: ProfileFile) -> None:
    """Refuse a database whose contact details or verified facts are not in the sample."""
    sample = file.profile.email if file.profile else None
    emails = session.scalars(select(models.Profile.email)).all()
    # A credential proposed to the demo stays unverified, and no CV can use it. Counting it would
    # stop the server from starting again.
    verified = select(models.Fact.id).where(models.Fact.verified_at.is_not(None))
    facts = set(session.scalars(verified))
    if any(email != sample for email in emails) or facts - {entry.id for entry in file.facts}:
        raise SeedRefused(
            "this database holds data that is not the fictional profile. The seed approves texts"
            " without asking, so it only runs on the database of the demo"
        )


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "profile",
        nargs="?",
        choices=[profile.value for profile in DemoProfile],
        default="senior-backend",
    )
    profile = DemoProfile(parser.parse_args(arguments).profile)
    engine = create_database_engine()
    try:
        with Session(engine) as session:
            seed(session, now=datetime.now(UTC), profile=profile)
            # Now and not on the first call, which API Gateway only waits 30 seconds for.
            embed_pending(session, LocalEmbedder())
            session.commit()
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
