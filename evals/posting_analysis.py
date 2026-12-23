"""Score the analysis of the fictional postings (docs/spec.md, section 9)."""

import tomllib
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from copilot.domain import DomainModel, PostingAnalysis, Requirement
from copilot.pipeline.analysis import AnalysisResult, normalize

ROOT = Path(__file__).parents[1]
CASES = ROOT / "evals" / "cases" / "posting_analysis.toml"
POSTINGS = ROOT / "data" / "sample" / "postings"

MATCH_THRESHOLD = 0.5
"""Word overlap (F1) from which two excerpts are the same requirement, cut at another place."""

DETAILS = ("company", "title", "seniority", "location")


class Case(DomainModel):
    posting: str
    company: str | None = None
    title: str | None = None
    seniority: str | None = None
    location: str | None = None
    requirements: tuple[Requirement, ...]

    @property
    def text(self) -> str:
        return (POSTINGS / self.posting).read_text(encoding="utf-8").strip()

    @property
    def expected(self) -> PostingAnalysis:
        return PostingAnalysis.model_validate(self.model_dump(exclude={"posting"}))


class CaseFile(DomainModel):
    cases: tuple[Case, ...]


def load_cases() -> tuple[Case, ...]:
    return CaseFile.model_validate(tomllib.loads(CASES.read_text(encoding="utf-8"))).cases


@dataclass
class Count:
    """How many items were expected, returned and right."""

    expected: int = 0
    returned: int = 0
    right: int = 0

    def __add__(self, other: "Count") -> "Count":
        return Count(
            self.expected + other.expected,
            self.returned + other.returned,
            self.right + other.right,
        )

    @property
    def f1(self) -> float:
        total = self.expected + self.returned
        return 2 * self.right / total if total else 1.0


@dataclass
class Score:
    requirements: Count = field(default_factory=Count)
    kinds: Count = field(default_factory=Count)
    """Must or nice, over the requirements that were found."""
    technologies: Count = field(default_factory=Count)
    details: Count = field(default_factory=Count)
    discarded: int = 0
    """Values that the model returned and the posting does not say."""
    problems: tuple[str, ...] = ()

    def __add__(self, other: "Score") -> "Score":
        return Score(
            self.requirements + other.requirements,
            self.kinds + other.kinds,
            self.technologies + other.technologies,
            self.details + other.details,
            self.discarded + other.discarded,
            self.problems + other.problems,
        )


def score(expected: PostingAnalysis, result: AnalysisResult) -> Score:
    actual = result.analysis
    pairs = match(expected.requirements, actual.requirements)
    found = {id(wanted) for wanted, _ in pairs}
    known = {id(got) for _, got in pairs}
    problems = [f"missing: {r.text}" for r in expected.requirements if id(r) not in found]
    problems += [f"not expected: {r.text}" for r in actual.requirements if id(r) not in known]
    problems += [
        f"{got.kind} instead of {wanted.kind}: {got.text}"
        for wanted, got in pairs
        if got.kind is not wanted.kind
    ]

    wanted_technologies = _technologies(expected.requirements)
    technologies = _technologies(actual.requirements)
    problems += [f"missing technology: {name}" for name in wanted_technologies - technologies]
    problems += [f"technology not expected: {name}" for name in technologies - wanted_technologies]

    right_details = 0
    for name in DETAILS:
        wanted_value, value = getattr(expected, name), getattr(actual, name)
        if normalize(wanted_value or "") == normalize(value or ""):
            right_details += 1
        else:
            problems.append(f"{name}: {value} instead of {wanted_value}")
    problems += [f"discarded {value}" for value in result.discarded]

    return Score(
        requirements=Count(len(expected.requirements), len(actual.requirements), len(pairs)),
        kinds=Count(len(pairs), len(pairs), sum(a.kind is b.kind for a, b in pairs)),
        technologies=Count(
            len(wanted_technologies),
            len(technologies),
            len(wanted_technologies & technologies),
        ),
        details=Count(len(DETAILS), len(DETAILS), right_details),
        discarded=len(result.discarded),
        problems=tuple(problems),
    )


def match(
    expected: Sequence[Requirement], actual: Sequence[Requirement]
) -> list[tuple[Requirement, Requirement]]:
    """Pair each expected requirement with at most one returned one, the most similar first."""
    candidates = sorted(
        (-overlap(wanted.text, got.text), i, j)
        for i, wanted in enumerate(expected)
        for j, got in enumerate(actual)
    )
    pairs: dict[int, int] = {}
    for difference, i, j in candidates:
        if -difference >= MATCH_THRESHOLD and i not in pairs and j not in pairs.values():
            pairs[i] = j
    return [(expected[i], actual[j]) for i, j in sorted(pairs.items())]


def overlap(a: str, b: str) -> float:
    """F1 of the words that two texts share."""
    words_a, words_b = _words(a), _words(b)
    shared = (words_a & words_b).total()
    return 2 * shared / (words_a.total() + words_b.total()) if shared else 0.0


def _words(text: str) -> Counter[str]:
    return Counter(word.strip(".,;:()") for word in normalize(text).split())


def _technologies(requirements: Iterable[Requirement]) -> set[str]:
    return {normalize(name) for r in requirements for name in r.technologies}


def describe(name: str, result: Score) -> str:
    return (
        f"{name:<26} {result.requirements.f1:>12.2f} {result.kinds.f1:>9.2f}"
        f" {result.technologies.f1:>12.2f} {result.details.f1:>7.2f} {result.discarded:>9}"
    )


HEADER = (
    f"{'':<26} {'requirements':>12} {'must/nice':>9}"
    f" {'technologies':>12} {'details':>7} {'discarded':>9}"
)
