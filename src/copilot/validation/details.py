"""Rule 8: a shorter line keeps the details of the text it comes from (docs/spec.md, section 7).

The other rules stop a line from saying too much. This one stops it from saying too little: without
its numbers and technologies, an achievement is true and says nothing.
"""

from collections.abc import Iterable, Sequence

from copilot.domain import DraftLine, Fact, LineRule, Rejection, Technology
from copilot.validation.names import find_names, technology_names
from copilot.validation.numbers import missing_numbers


def check_details(
    line: DraftLine, source: str, facts: Sequence[Fact], known_technologies: Iterable[Technology]
) -> Rejection | None:
    """Reject the line if `source`, its approved text, has a number or technology that it lost."""
    if line.text == source:
        return None
    cited = [fact for fact in facts if fact.id in line.fact_ids]
    lost = missing_numbers(line, source, cited)
    groups = [technology_names([technology]) for technology in known_technologies]
    everything = {name for group in groups for name in group}
    for start, end in find_names(source, everything):
        name = source[start:end]
        # Any other name of the same technology is enough.
        same = {
            other
            for group in groups
            if name.casefold() in {known.casefold() for known in group}
            for other in group
        }
        if not find_names(line.text, same) and name not in lost:
            lost.append(name)
    if not lost:
        return None
    return Rejection(
        rule=LineRule.LOST_DETAILS,
        reason=f"numbers or technologies of the approved text that were cut: {', '.join(lost)}",
    )
