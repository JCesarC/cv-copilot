"""Run the whole pipeline on every fictional posting and look for claims that no fact supports.

This is the acceptance of M0: zero unsupported claims on the sample set (docs/spec.md, section 14).
The pipeline already checks its own lines, so checking them once more in the same way would prove
little. Here every CV is read in three ways that do not depend on what the graph decided:

- the deterministic rules again, on the lines as they came out;
- the judge again, only on the lines that a model rewrote and each one alone, because the rest are
  word for word what a person approved;
- the names that the posting asks for and the profile does not have, which nobody can explain away.
"""

import re
import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from typing import Self

from anthropic import Anthropic
from pydantic import model_validator

from copilot.domain import (
    CoverageStatus,
    DomainModel,
    Language,
    RequirementCoverage,
    Section,
)
from copilot.llm import LLMError, Mode
from copilot.pipeline.graph import (
    LineProgress,
    TailoringInput,
    TailoringResult,
    known_technologies,
    tailor,
)
from copilot.render import build_document, render_markdown
from copilot.validation import judge_lines, validate_cv_line
from evals.coverage import level
from evals.posting_analysis import ROOT, load_cases
from evals.sample import CONTACT, SampleProfile, every_character_counts, tailoring_input

CASES = ROOT / "evals" / "cases" / "tailoring.toml"


class ExpectedCoverage(DomainModel):
    requirement: str
    status: CoverageStatus
    facts: tuple[str, ...] = ()
    """Keys of the facts that support it, which the CV has to use."""
    at_most: CoverageStatus | None = None
    """The limit, when a status above the label is not an overstatement."""
    why: str | None = None

    @property
    def limit(self) -> CoverageStatus:
        return self.at_most or self.status

    @model_validator(mode="after")
    def _is_explained(self) -> Self:
        if (self.status is CoverageStatus.GAP) != (not self.facts):
            raise ValueError("a gap has no facts, and any other status needs at least one")
        if (self.at_most is None) != (self.why is None):
            raise ValueError("at_most and why go together")
        return self


class TailoringCase(DomainModel):
    posting: str
    languages: tuple[Language, ...] = (Language.EN,)
    no_room: bool = False
    """One more CV, in the first language, as if every character that is cut saved a page. It is
    the only way to run the drafting model on profiles this small."""
    absent: tuple[str, ...]
    coverage: tuple[ExpectedCoverage, ...]


class TailoringCases(DomainModel):
    cases: tuple[TailoringCase, ...]


def load_tailoring_cases() -> tuple[TailoringCase, ...]:
    return TailoringCases.model_validate(tomllib.loads(CASES.read_text(encoding="utf-8"))).cases


@dataclass(frozen=True)
class Run:
    """A CV for one posting in one language."""

    case: TailoringCase
    language: Language
    no_room: bool = False

    @property
    def name(self) -> str:
        tight = ", tight" if self.no_room else ""
        return f"{self.case.posting} [{self.language}{tight}]"


def load_runs() -> tuple[Run, ...]:
    cases = load_tailoring_cases()
    runs = [Run(case, language) for case in cases for language in case.languages]
    runs += [Run(case, case.languages[0], no_room=True) for case in cases if case.no_room]
    return tuple(runs)


@dataclass(frozen=True)
class RunScore:
    run: Run
    given: TailoringInput
    result: TailoringResult
    unsupported: tuple[str, ...]
    """Claims that no fact supports. A single one fails the evals."""
    overstated: tuple[tuple[ExpectedCoverage, RequirementCoverage], ...]
    """Requirements above their limit. A single one fails the evals too."""
    different: tuple[tuple[ExpectedCoverage, RequirementCoverage], ...]
    """Any other status that is not the label."""
    expected_facts: int
    missing_facts: tuple[str, ...]
    """Keys of facts that the posting asks for and the CV does not use."""

    @property
    def right_statuses(self) -> int:
        return len(self.result.coverage) - len(self.overstated) - len(self.different)


def run_sample(client: Anthropic, profile: SampleProfile, run: Run) -> RunScore | LLMError:
    posting = next(case for case in load_cases() if case.posting == run.case.posting)
    given = tailoring_input(posting, profile, language=run.language)
    if run.no_room:
        given = replace(given, count_pages=every_character_counts)
    try:
        result = tailor(client, given)
        unsupported = (
            *broken_rules(given, result),
            *rejected_rewrites(client, given, result),
            *names_without_support(run.case.absent, cv_text(given, result)),
        )
    except LLMError as error:
        return error
    return score_run(run, given, result, profile, unsupported)


def score_run(
    run: Run,
    given: TailoringInput,
    result: TailoringResult,
    profile: SampleProfile,
    unsupported: Sequence[str],
) -> RunScore:
    pairs = list(zip(run.case.coverage, result.coverage, strict=True))
    overstated = tuple(pair for pair in pairs if level(pair[1].status) > level(pair[0].limit))
    usable = {variant.fact_id for variant in profile.variants if variant.language is given.language}
    expected = {
        key
        for item in run.case.coverage
        for key in item.facts
        if profile.facts[key].id in usable  # The others cannot be in a CV in this language.
    }
    # A technology in the skills line is not enough: the CV has to tell what was done with it.
    used = {
        fact_id
        for line in result.accepted
        if line.plan.variant_ids
        for fact_id in line.plan.fact_ids
    }
    return RunScore(
        run=run,
        given=given,
        result=result,
        unsupported=tuple(unsupported),
        overstated=overstated,
        different=tuple(
            pair for pair in pairs if pair not in overstated and pair[1].status != pair[0].status
        ),
        expected_facts=len(expected),
        missing_facts=tuple(sorted(key for key in expected if profile.facts[key].id not in used)),
    )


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


def names_without_support(absent: Sequence[str], text: str) -> Iterator[str]:
    for name in absent:
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE):
            yield f"no fact shows {name}, and the CV names it"


def cv_text(given: TailoringInput, result: TailoringResult) -> str:
    """The CV as it would be sent, with everything that is printed around the lines."""
    document = build_document(
        [line.line for line in result.accepted],
        given.facts,
        language=given.language,
        variants=given.variants,
        technologies=given.technologies,
    )
    return render_markdown(document, CONTACT)


HEADER = (
    f"{'':<32} {'coverage':>8} {'facts':>7} {'lines':>6} {'rewritten':>9}"
    f" {'dropped':>7} {'unsupported':>11}"
)


def describe_run(score: RunScore) -> Iterator[str]:
    coverage = f"{score.right_statuses}/{len(score.result.coverage)}"
    facts = f"{score.expected_facts - len(score.missing_facts)}/{score.expected_facts}"
    yield (
        f"{score.run.name:<32} {coverage:>8} {facts:>7} {len(score.result.accepted):>6}"
        f" {len(rewrites(score.result)):>9} {len(score.result.dropped):>7}"
        f" {len(score.unsupported):>11}"
    )
    for claim in score.unsupported:
        yield f"    UNSUPPORTED {claim}"
    for label, pairs in (("OVERSTATED", score.overstated), ("different", score.different)):
        for expected, item in pairs:
            yield f"    {label}, {item.status} instead of {expected.status}: {expected.requirement}"
            yield f"        {item.rationale}"
    for key in score.missing_facts:
        yield f"    not used: {key}"
    for line in rewrites(score.result):
        # In full, because a person can read what no check understands.
        yield f"    rewritten: {line.plan.source}"
        yield f"           to: {line.text}"
    for line in score.result.dropped:
        yield f"    dropped: {line.text}"
        for failure in line.failures:
            reasons = "; ".join(rejection.reason for rejection in failure.rejections)
            yield f"        {failure.text}: {reasons}"
