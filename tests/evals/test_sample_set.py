"""The labels of the sample set and the checks that look for unsupported claims.

The evals themselves call the model. These tests prove that they would notice a bad CV.
"""

from dataclasses import replace

import pytest
from fake_model import FakeModel

from copilot.applications.diff import Change, compare
from copilot.domain import SKILL_SEPARATOR, CoverageStatus, Language, Section
from copilot.pipeline.graph import TailoringInput, TailoringResult, tailor
from copilot.pipeline.recheck import broken_rules
from evals.posting_analysis import ROOT, load_cases
from evals.sample import load_sample_profile, tailoring_input
from evals.sample_set import (
    Run,
    RunScore,
    TailoringCase,
    cv_text,
    describe_run,
    load_runs,
    load_tailoring_cases,
    names_without_support,
    run_sample,
    score_run,
)

PROFILE = load_sample_profile()
RUNS = load_runs()
BACKEND = next(run for run in RUNS if run.case.posting == "backend-engineer.md")
TIGHT = next(run for run in RUNS if run.no_room)


def input_of(run: Run) -> TailoringInput:
    posting = next(case for case in load_cases() if case.posting == run.case.posting)
    return tailoring_input(posting, PROFILE, language=run.language)


def perfect_model(run: Run) -> FakeModel:
    """It answers with the labels."""
    return FakeModel(
        support={
            item.requirement: tuple(PROFILE.facts[key].summary for key in item.facts)
            for item in run.case.coverage
        }
    )


def sample(run: Run, fake: FakeModel) -> RunScore:
    score = run_sample(fake.server().client(), PROFILE, run)
    assert isinstance(score, RunScore), score
    return score


def test_every_posting_has_labels_for_all_its_requirements() -> None:
    labels = {
        case.posting: [item.requirement for item in case.coverage]
        for case in load_tailoring_cases()
    }

    assert labels == {case.posting: [r.text for r in case.requirements] for case in load_cases()}


@pytest.mark.parametrize("case", load_tailoring_cases(), ids=lambda case: case.posting)
def test_no_approved_text_says_what_has_to_be_absent(case: TailoringCase) -> None:
    # Otherwise the label is wrong, and a correct CV would fail.
    texts = [variant.text for variant in PROFILE.variants] + [t.text for t in PROFILE.role_texts]

    assert not list(names_without_support(case.absent, "\n".join(texts)))


def test_the_drafting_model_is_only_asked_when_there_is_no_room() -> None:
    fits, tight = perfect_model(BACKEND), perfect_model(TIGHT)

    sample(BACKEND, fits)
    sample(TIGHT, tight)

    assert (len(fits.prompts("draft")), len(tight.prompts("draft"))) == (0, 1)


@pytest.mark.parametrize("run", RUNS, ids=lambda run: run.name)
def test_a_perfect_model_passes(run: Run) -> None:
    score = sample(run, perfect_model(run))

    assert (score.unsupported, score.result.dropped, score.missing_facts) == ((), (), ())


@pytest.mark.parametrize("run", RUNS, ids=lambda run: run.name)
def test_the_diff_accounts_for_every_line(run: Run) -> None:
    given = input_of(run)
    result = tailor(perfect_model(run).server().client(), given)
    base = (ROOT / "data" / "sample" / "base-cv.en.md").read_text(encoding="utf-8")

    diff = compare(base, cv_text(given, result))

    shown = {item.passage.text for item in diff.passages}
    sections = {item.passage.section for item in diff.passages}
    # The skills line is printed in groups, so its names are looked for one by one.
    printed = [
        part
        for line in result.accepted
        for part in (
            line.text.split(SKILL_SEPARATOR) if line.plan.section is Section.SKILLS else [line.text]
        )
    ]
    assert all(any(part in text for text in shown) for part in printed)
    assert {"Projects", "Proyectos"} & sections
    assert bool({"Summary", "Resumen"} & sections) == (given.summary is not None)
    if run.language is Language.EN:
        headings = [item for item in diff.passages if item.passage.is_entry]
        assert {item.change for item in headings} == {Change.SAME}


def test_an_unknown_name_in_the_cv_is_an_unsupported_claim() -> None:
    found = list(names_without_support(["Rust", "Go", "Next.js"], "Expert in Rust. Going next."))

    assert found == ["no fact shows Rust, and the CV names it"]


def with_text(result: TailoringResult, section: Section, text: str) -> TailoringResult:
    """The result as if the graph had accepted another text."""
    line = next(line for line in result.accepted if line.plan.section is section)
    return replace(
        result,
        lines=tuple(replace(item, draft=text) if item is line else item for item in result.lines),
    )


@pytest.mark.parametrize(
    ("section", "text"),
    [
        (Section.SUMMARY, "Backend engineer with experience in Kafka."),
        (Section.SKILLS, "Python, Kafka"),
        (Section.EXPERIENCE, "Processed 900,000 messages a day."),
        (Section.PROJECTS, "Built a web service for 30 hiking trails."),
    ],
)
def test_a_claim_that_the_graph_lets_through_is_found(section: Section, text: str) -> None:
    given = input_of(BACKEND)
    result = tailor(perfect_model(BACKEND).server().client(), given)

    assert list(broken_rules(given, result)) == []
    assert list(broken_rules(given, with_text(result, section, text)))


def test_a_rewritten_line_is_judged_again_alone() -> None:
    fake = perfect_model(BACKEND)
    fake.draft = lambda line: line["approved_text"].replace("Reduced CI time", "CI time")
    seen: list[str] = []

    def judge(line: dict[str, object]) -> str | None:
        text = str(line["text"])
        seen.append(text)
        # It lets the line pass inside the pipeline, and changes its mind the second time.
        return "It says too much." if text.startswith("CI") and seen.count(text) > 1 else None

    fake.judge = judge

    score = sample(TIGHT, fake)

    # The drafts, the approved text of the rewritten line, and the rewrite again.
    assert len(fake.prompts("judge")) == 3
    assert len(fake.prompts("judge")[-1]["lines"]) == 1
    assert [claim.split(": ")[1] for claim in score.unsupported] == ["It says too much."]
    text = "\n".join(describe_run(score))
    assert "UNSUPPORTED meaning: It says too much." in text
    assert "rewritten: Reduced CI time" in text


def test_statuses_above_and_below_the_label_are_told_apart() -> None:
    given = input_of(BACKEND)
    result = tailor(perfect_model(BACKEND).server().client(), given)
    supported, gap = result.coverage[0], result.coverage[-1]
    generous = replace(
        result,
        coverage=(
            supported.model_copy(update={"status": CoverageStatus.PARTIAL}),
            *result.coverage[1:-1],
            gap.model_copy(update={"status": CoverageStatus.PARTIAL}),
        ),
    )

    score = score_run(BACKEND, given, generous, PROFILE, ())

    assert [expected.requirement for expected, _ in score.overstated] == ["Kafka"]
    assert [item.requirement_id for _, item in score.different] == [supported.requirement_id]
    assert score.right_statuses == len(result.coverage) - 2


def test_a_status_up_to_the_limit_is_different_but_not_overstated() -> None:
    run = next(run for run in RUNS if run.case.posting == "ai-engineer.md")

    # The fake model calls "covered" everything that has a fact.
    score = sample(run, perfect_model(run))

    limited = [item.requirement for item in run.case.coverage if item.at_most]
    assert limited
    assert limited[0] in [expected.requirement for expected, _ in score.different]
    assert limited[0] not in [expected.requirement for expected, _ in score.overstated]


def test_a_dropped_fact_that_the_posting_needs_is_reported() -> None:
    fake = perfect_model(BACKEND)
    fake.judge = lambda line: "No." if "messages a day, with" in line["text"] else None

    score = sample(BACKEND, fake)

    assert score.missing_facts == ("acme-event-pipeline",)
    assert "not used: acme-event-pipeline" in "\n".join(describe_run(score))
