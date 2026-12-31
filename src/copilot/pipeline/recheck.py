"""Check a finished CV again without trusting the pipeline that made it."""

from collections.abc import Iterator

from anthropic import Anthropic

from copilot.domain import Section
from copilot.llm import Mode
from copilot.pipeline.graph import (
    LineProgress,
    TailoringInput,
    TailoringResult,
    known_technologies,
)
from copilot.validation import judge_lines, validate_cv_line


def broken_rules(given: TailoringInput, result: TailoringResult) -> Iterator[str]:
    known = known_technologies(given.technologies, given.requirements)
    for line in result.accepted:
        for rejection in validate_cv_line(
            line.line,
            given.facts,
            known_technologies=known,
            variants=given.variants,
            language=given.language,
            role_text={Section.HEADLINE: given.headline, Section.SUMMARY: given.summary}.get(
                Section(line.plan.section)
            ),
        ):
            yield f"{rejection.rule}: {rejection.reason}: {line.text}"


def rewrites(result: TailoringResult) -> tuple[LineProgress, ...]:
    return tuple(line for line in result.accepted if line.text != line.plan.source)


def rejected_rewrites(
    client: Anthropic, given: TailoringInput, result: TailoringResult
) -> Iterator[str]:
    for line in rewrites(result):
        # The better judge in every mode: a model should not be the only check of its own work.
        (rejection,) = judge_lines(client, [line.line], given.facts, mode=Mode.QUALITY)
        if rejection:
            yield f"{rejection.rule}: {rejection.reason}: {line.text}"
