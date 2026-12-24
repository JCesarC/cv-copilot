"""Check the judge against hand-labeled lines, and run the whole pipeline once with the real model.

The pipeline run has no expected result yet: it shows that the prompts work together. The expected
facts and lines of every posting come with the acceptance of M0 (docs/spec.md, section 9).
"""

import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from anthropic import Anthropic

from copilot.domain import DomainModel, DraftLine, FactKind, Rejection, Section
from copilot.pipeline.graph import TailoringInput, TailoringResult
from copilot.validation import judge_lines
from evals.posting_analysis import ROOT
from evals.sample import SampleProfile

CASES = ROOT / "evals" / "cases" / "judge.toml"
POSTING = "backend-engineer.md"
"""The posting of the whole run."""


class LabeledLine(DomainModel):
    fact: str
    """Key of the fact in the fictional profile."""
    text: str
    supported: bool
    why: str | None = None


class LabeledLines(DomainModel):
    lines: tuple[LabeledLine, ...]


def load_labeled_lines() -> tuple[LabeledLine, ...]:
    return LabeledLines.model_validate(tomllib.loads(CASES.read_text(encoding="utf-8"))).lines


@dataclass(frozen=True)
class JudgeScore:
    total: int
    missed: tuple[LabeledLine, ...]
    """Unsupported lines that the judge accepted. A single one fails the run."""
    refused: tuple[tuple[LabeledLine, Rejection], ...]
    """Supported lines that the judge rejected. They cost a retry, not a false claim."""

    @property
    def agreement(self) -> float:
        return 1 - (len(self.missed) + len(self.refused)) / self.total


def run_judge(client: Anthropic, profile: SampleProfile) -> JudgeScore:
    labeled = load_labeled_lines()
    lines = [
        DraftLine(
            section=Section.PROJECTS if fact.kind is FactKind.PROJECT else Section.EXPERIENCE,
            text=item.text,
            fact_ids=(fact.id,),
        )
        for item in labeled
        for fact in (profile.facts[item.fact],)
    ]
    return score_judge(labeled, judge_lines(client, lines, profile.facts.values()))


def score_judge(
    labeled: Sequence[LabeledLine], rejections: Sequence[Rejection | None]
) -> JudgeScore:
    pairs = list(zip(labeled, rejections, strict=True))
    return JudgeScore(
        total=len(pairs),
        missed=tuple(item for item, rejection in pairs if not item.supported and not rejection),
        refused=tuple(
            (item, rejection) for item, rejection in pairs if item.supported and rejection
        ),
    )


def describe_judge(score: JudgeScore) -> Iterator[str]:
    yield f"Judge, {score.total} labeled lines: agreement {score.agreement:.2f}"
    for item in score.missed:
        yield f"    accepted, but {item.why}: {item.text}"
    for item, rejection in score.refused:
        yield f"    rejected a supported line: {item.text}\n        {rejection.reason}"


def describe_result(
    given: TailoringInput, result: TailoringResult, profile: SampleProfile
) -> Iterator[str]:
    yield f"Pipeline on {POSTING}: {len(result.accepted)} lines, {len(result.dropped)} dropped"
    for requirement, item in zip(given.requirements, result.coverage, strict=True):
        facts = ", ".join(profile.key(fact_id) for fact_id in item.fact_ids)
        yield f"    [{item.status}] {requirement.text}" + (f" <- {facts}" if facts else "")
    for line in result.lines:
        yield f"    {line.outcome}, attempt {line.attempts}: {line.text}"
        for failure in line.failures:
            reasons = "; ".join(rejection.reason for rejection in failure.rejections)
            yield f"        rejected: {failure.text}\n            {reasons}"
