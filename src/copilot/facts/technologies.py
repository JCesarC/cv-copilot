"""One vocabulary of technologies, so that "Postgres" and "PostgreSQL" are the same thing.

Rule 3 of docs/spec.md, section 7 is alias-aware. That only works if every name and alias belongs to
a single technology.
"""

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db import models
from copilot.domain import Technology
from copilot.facts.profile_file import ProfileFileError


def load_known_technologies(session: Session) -> list[Technology]:
    """The vocabulary that rule 3 recognizes and the skills section groups.

    A name that only unverified facts use is left out, so that a proposal that nobody confirmed
    cannot change what the checks say about a CV.
    """
    rows = session.scalars(select(models.Technology))
    unverified = _technologies_of_facts(session, verified=False)
    verified = _technologies_of_facts(session, verified=True)
    return [Technology.model_validate(row) for row in rows if row.id not in unverified - verified]


def _technologies_of_facts(session: Session, *, verified: bool) -> set[UUID]:
    link = models.fact_technologies
    condition = (
        models.Fact.verified_at.is_not(None) if verified else models.Fact.verified_at.is_(None)
    )
    query = select(link.c.technology_id).join(models.Fact, models.Fact.id == link.c.fact_id)
    return set(session.scalars(query.where(condition)))


class TechnologyCatalog:
    """The stored technologies, updated with the ones that a profile file declares."""

    def __init__(self, stored: Iterable[Technology], declared: Iterable[Technology]) -> None:
        self._stored = {technology.name.lower(): technology for technology in stored}
        declared_by_name = {technology.name.lower(): technology for technology in declared}
        declared_aliases = {
            alias.lower(): technology.name
            for technology in declared_by_name.values()
            for alias in technology.aliases
        }
        # A name that was stored before anybody declared it as an alias of something else.
        self.absorbed = {
            name: declared_aliases[name]
            for name in self._stored
            if name in declared_aliases and name not in declared_by_name
        }
        """Stored technologies (lower case) that become an alias of another one."""
        self._technologies = {
            name: technology
            for name, technology in (self._stored | declared_by_name).items()
            if name not in self.absorbed
        }
        self._names: dict[str, str] = {}
        for technology in self._technologies.values():
            self._register(technology)

    def _register(self, technology: Technology) -> None:
        for term in (technology.name, *technology.aliases):
            owner = self._names.setdefault(term.lower(), technology.name)
            if owner != technology.name:
                raise ProfileFileError(
                    f'technology "{term}" is ambiguous: it belongs to {owner} and {technology.name}'
                )

    def resolve(self, term: str) -> Technology:
        """Find a technology by name or alias, and add it if nobody has mentioned it before."""
        name = self._names.get(term.lower())
        if name is None:
            technology = Technology(name=term)
            self._technologies[term.lower()] = technology
            self._register(technology)
            return technology
        return self._technologies[name.lower()]

    def stored_version(self, technology: Technology) -> Technology | None:
        return self._stored.get(technology.name.lower())

    def changes(self) -> list[Technology]:
        """Technologies that are new or have another spelling or other aliases."""
        return [
            technology
            for technology in self._technologies.values()
            if self.stored_version(technology) != technology
        ]
