"""Rule 3: every technology in a line must be in the facts it cites."""

from collections.abc import Iterable, Sequence

from copilot.domain import DraftLine, FactInput, LineRule, Rejection, Technology
from copilot.validation.names import blank, find_names, technology_names


def check_technologies(
    line: DraftLine, facts: Sequence[FactInput], known_technologies: Iterable[Technology]
) -> Rejection | None:
    """Reject the line if it names a known technology that the cited facts do not have.

    `known_technologies` is what makes a technology recognizable in free text: the whole
    `technologies` table plus the ones the posting asks for, which are the likeliest to leak into a
    draft. A name outside that list is still caught by `check_identity` as an unknown name.
    """
    cited = [technology for fact in facts for technology in fact.technologies]
    technologies = [*known_technologies, *cited]
    names = technology_names(technologies)
    # Names of the same technology support each other: "K8s" is fine if the fact says "Kubernetes".
    synonyms = [
        {name.casefold() for name in technology_names([technology])} for technology in technologies
    ]

    def mentioned_in(text: str) -> list[str]:
        return [text[start:end] for start, end in find_names(text, names)]

    supported = {name.casefold() for name in technology_names(cited)}
    for fact in facts:
        for text in (fact.summary, fact.context, fact.title):
            supported.update(name.casefold() for name in mentioned_in(text or ""))

    # An employer called "Spark Labs" is not a claim about Spark.
    organizations = {fact.organization for fact in facts if fact.organization}
    text = blank(line.text, find_names(line.text, organizations))
    unsupported = [
        name
        for name in mentioned_in(text)
        if not any(name.casefold() in group and group & supported for group in synonyms)
    ]
    if not unsupported:
        return None
    return Rejection(
        rule=LineRule.TECHNOLOGIES,
        reason=f"technologies that are not in the cited facts: {', '.join(unsupported)}",
    )
