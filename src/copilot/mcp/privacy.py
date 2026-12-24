"""Keep contact details and evidence out of what the tools return (docs/spec.md, section 10).

The results of a tool enter the conversation of the MCP client. The maintainer accepts that for
facts, coverage and CV lines, and for nothing that says how to reach them or where the proof is.
The tools do not read those values into their results in the first place. This is the second lock,
for the same value written inside the text of a fact, a posting or a note.
"""

import re
from collections.abc import Iterable, Iterator

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db import models

HIDDEN = "[hidden]"

_MIN_LENGTH = 4
"""A shorter value would hide ordinary words."""


class Redactor:
    def __init__(self, values: Iterable[str]) -> None:
        patterns = sorted(
            {pattern for value in values for pattern in _patterns(value)}, key=len, reverse=True
        )
        self._pattern = re.compile("|".join(patterns), re.IGNORECASE) if patterns else None

    @classmethod
    def load(cls, session: Session) -> "Redactor":
        values: list[str] = []
        for profile in session.scalars(select(models.Profile)):
            values += [profile.full_name, profile.email, profile.phone or ""]
            values.append(profile.location or "")
            values += [str(link.url) for link in profile.links]
        for evidence in session.scalars(select(models.Fact.evidence)):
            values += [item.reference for item in evidence]
        return cls(values)

    def text(self, value: str) -> str:
        return self._pattern.sub(HIDDEN, value) if self._pattern else value

    def clean[T: BaseModel](self, result: T) -> T:
        """A copy of the result without any of the values in any of its strings."""
        return type(result).model_validate(self._walk(result.model_dump(mode="json")))

    def _walk(self, value: object) -> object:
        match value:
            case str():
                return self.text(value)
            case dict():
                return {key: self._walk(item) for key, item in value.items()}
            case list():
                return [self._walk(item) for item in value]
        return value


def _patterns(value: str) -> Iterator[str]:
    value = value.strip()
    # A link is usually written without its scheme, as CVs show it.
    value = re.sub(r"^https?://(www\.)?", "", value, flags=re.IGNORECASE).rstrip("/")
    if len(value) < _MIN_LENGTH:
        return
    if re.fullmatch(r"\+?[\d\s().-]+", value):
        # A phone number, however it is spaced.
        digits = re.sub(r"\D", "", value)
        if len(digits) >= 7:
            yield r"\+?" + r"[\s().-]*".join(digits)
            return
    yield re.escape(value)
