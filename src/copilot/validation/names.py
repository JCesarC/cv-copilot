"""Find known names (technologies, organizations, titles) in the text of a CV line."""

import re
from collections.abc import Iterable, Sequence

from copilot.domain import FactInput, Technology

Span = tuple[int, int]

_SHORT_NAME = 3


def blank(text: str, spans: Iterable[Span]) -> str:
    """Replace the spans with spaces. Positions in the text do not move."""
    for start, end in spans:
        text = text[:start] + " " * (end - start) + text[end:]
    return text


def find_names(text: str, names: Iterable[str]) -> tuple[Span, ...]:
    """Find whole names, the longest first, so "React Native" is not also found as "React".

    Case is ignored except for names of up to three characters: "Go" and "R" are technologies, "go"
    is a verb.
    """
    alternatives = [
        re.escape(name) if len(name) <= _SHORT_NAME else rf"(?i:{re.escape(name)})"
        for name in sorted(set(names), key=lambda name: (-len(name), name))
    ]
    if not alternatives:
        return ()
    # The edges keep "C" out of "C++", "Node" out of "Node.js" and "R" out of "R&D".
    pattern = rf"(?<![\w&])(?:{'|'.join(alternatives)})(?![\w+#&]|\.\w)"
    return tuple(match.span() for match in re.finditer(pattern, text))


def technology_names(technologies: Iterable[Technology]) -> set[str]:
    return {name for technology in technologies for name in (technology.name, *technology.aliases)}


def cited_names(facts: Sequence[FactInput]) -> set[str]:
    """Technologies, organizations and titles of the facts, as they are recorded."""
    names = technology_names(technology for fact in facts for technology in fact.technologies)
    return names | {name for fact in facts for name in (fact.organization, fact.title) if name}
