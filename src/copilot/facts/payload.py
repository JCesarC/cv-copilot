"""What a prompt shows of a fact."""

from typing import Any

from copilot.domain import Fact, Language
from copilot.render.periods import format_period


def fact_payload(fact: Fact) -> dict[str, Any]:
    """The content of a fact, without its evidence.

    Evidence is left out on purpose: no step needs it, and its links can identify the maintainer.
    """
    values = {
        "kind": fact.kind.value,
        "organization": fact.organization,
        "title": fact.title,
        "dates": format_period(fact, Language.EN),
        "summary": fact.summary,
        "context": fact.context,
        "metrics": [
            f"{metric.label}: {metric.value:f} {metric.unit or metric.kind.value}"
            for metric in fact.metrics
        ],
        "technologies": [technology.name for technology in fact.technologies],
    }
    return {name: value for name, value in values.items() if value}
