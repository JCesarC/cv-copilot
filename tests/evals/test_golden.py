from pathlib import Path

import pytest

from copilot.pipeline.analysis import find_excerpt
from copilot.pipeline.golden import GoldenError, load_case, score_case
from evals.golden.__main__ import FOLDER, score_public_cases
from evals.sample import load_sample_profile

CASES = sorted((FOLDER / "cases").glob("*.toml"))


@pytest.mark.parametrize("path", CASES, ids=lambda path: path.stem)
def test_each_requirement_is_quoted_from_its_posting(path: Path) -> None:
    case = load_case(path)

    for requirement in case.requirements:
        assert find_excerpt(requirement.text, case.posting) is not None, requirement.text


def test_the_selection_is_not_worse_than_when_the_cases_were_written() -> None:
    scores = score_public_cases().values()

    assert len(scores) == 6
    assert sum(score.recall for score in scores) / len(scores) >= 0.80
    assert sum(score.precision for score in scores) / len(scores) >= 0.54


def test_a_case_that_names_an_unknown_fact_is_refused() -> None:
    case = load_case(CASES[0]).model_copy(update={"expected": ("no-such-fact",)})
    profile = load_sample_profile(FOLDER / "profile.toml")

    with pytest.raises(GoldenError, match="no-such-fact"):
        score_case(
            case, facts=tuple(profile.facts.values()), variants=profile.variants, summary=None
        )
