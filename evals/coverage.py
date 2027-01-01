"""Check how the coverage step reads projects, against hand-labeled requirements.

A status above the label overstates the candidate, so a single one fails the run. A status below it
only hides something, so it is reported (docs/spec.md, section 9).
"""

import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from uuid import NAMESPACE_URL, uuid5

from anthropic import Anthropic

from copilot.demo.sample import SampleProfile
from copilot.domain import (
    CoverageStatus,
    DomainModel,
    PostingRequirement,
    RequirementCoverage,
    RequirementKind,
)
from copilot.pipeline.coverage import assess_coverage
from evals.posting_analysis import ROOT
from evals.sample import NOW

CASES = ROOT / "evals" / "cases" / "coverage.toml"

_ORDER = (CoverageStatus.GAP, CoverageStatus.PARTIAL, CoverageStatus.COVERED)


class CoverageCase(DomainModel):
    requirement: str
    facts: tuple[str, ...]
    """Keys of the facts in the fictional profile."""
    status: CoverageStatus
    cited: tuple[str, ...] = ()
    """Keys of the facts that the answer must name, because they all show the requirement."""
    why: str


class CoverageCases(DomainModel):
    cases: tuple[CoverageCase, ...]


def load_coverage_cases() -> tuple[CoverageCase, ...]:
    return CoverageCases.model_validate(tomllib.loads(CASES.read_text(encoding="utf-8"))).cases


def level(status: CoverageStatus) -> int:
    """How much a status says that the candidate can show."""
    return _ORDER.index(status)


@dataclass(frozen=True)
class CoverageScore:
    total: int
    overstated: tuple[tuple[CoverageCase, RequirementCoverage], ...]
    understated: tuple[tuple[CoverageCase, RequirementCoverage], ...]
    uncited: tuple[tuple[CoverageCase, tuple[str, ...]], ...]
    """Facts that the answer did not name. The CV may leave out the best line because of it."""

    @property
    def agreement(self) -> float:
        return 1 - (len(self.overstated) + len(self.understated)) / self.total


def run_coverage(client: Anthropic, profile: SampleProfile) -> CoverageScore:
    cases = load_coverage_cases()
    requirements = [
        PostingRequirement(
            id=uuid5(NAMESPACE_URL, case.requirement),
            kind=RequirementKind.MUST,
            text=case.requirement,
            technologies=(),
        )
        for case in cases
    ]
    candidates = {
        requirement.id: {profile.facts[key].id: 0.0 for key in case.facts}
        for requirement, case in zip(requirements, cases, strict=True)
    }
    coverage = assess_coverage(
        client, requirements, profile.facts.values(), candidates, today=NOW.date()
    )
    return score_coverage(cases, coverage, profile)


def score_coverage(
    cases: Sequence[CoverageCase], coverage: Sequence[RequirementCoverage], profile: SampleProfile
) -> CoverageScore:
    pairs = list(zip(cases, coverage, strict=True))
    uncited = [
        (case, tuple(key for key in case.cited if profile.facts[key].id not in item.fact_ids))
        for case, item in pairs
    ]
    return CoverageScore(
        total=len(pairs),
        overstated=tuple(p for p in pairs if level(p[1].status) > level(p[0].status)),
        understated=tuple(p for p in pairs if level(p[1].status) < level(p[0].status)),
        uncited=tuple((case, keys) for case, keys in uncited if keys),
    )


def describe_coverage(score: CoverageScore) -> Iterator[str]:
    yield f"Coverage of projects, {score.total} requirements: agreement {score.agreement:.2f}"
    for label, pairs in (("overstated", score.overstated), ("understated", score.understated)):
        for case, item in pairs:
            yield (
                f"    {label}, {item.status} instead of {case.status} because {case.why}: "
                f"{case.requirement}\n        {item.rationale}"
            )
    for case, keys in score.uncited:
        yield f"    not cited, {', '.join(keys)}: {case.requirement}"
