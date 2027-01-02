"""Check the judge against hand-labeled lines (docs/spec.md, section 9)."""

import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Self

from anthropic import Anthropic
from pydantic import model_validator

from copilot.demo.sample import SampleProfile
from copilot.domain import DomainModel, DraftLine, FactKind, Rejection, Section
from copilot.validation import judge_lines
from evals.posting_analysis import ROOT

CASES = ROOT / "evals" / "cases" / "judge.toml"


class LabeledLine(DomainModel):
    fact: str | None = None
    """Key of the fact in the fictional profile."""
    summary_of: tuple[str, ...] = ()
    """Keys of the facts, when the line is a summary."""
    headline_of: tuple[str, ...] = ()
    """The same, when it is a headline."""
    text: str
    supported: bool
    why: str | None = None

    @model_validator(mode="after")
    def _about_one_thing(self) -> Self:
        if sum(map(bool, (self.fact, self.summary_of, self.headline_of))) != 1:
            raise ValueError("a line has a fact, or the facts of a summary or of a headline")
        return self

    def draft(self, profile: SampleProfile) -> DraftLine:
        keys = self.headline_of or self.summary_of or (self.fact or "",)
        facts = [profile.facts[key] for key in keys]
        if self.headline_of:
            section = Section.HEADLINE
        elif self.summary_of:
            section = Section.SUMMARY
        elif facts[0].kind is FactKind.PROJECT:
            section = Section.PROJECTS
        else:
            section = Section.EXPERIENCE
        return DraftLine(section=section, text=self.text, fact_ids=tuple(f.id for f in facts))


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
    lines = [item.draft(profile) for item in labeled]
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
