"""The recorded examples of the demo: what they show still passes the free rules."""

from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from copilot.demo.example import Example, ExampleLine
from copilot.demo.profiles import PROFILE_FILES, DemoProfile
from copilot.demo.render import render_example, write_pdfs
from copilot.domain import DraftLine, LineRule, Rejection, Technology
from copilot.render import Template
from copilot.validation import validate_cv_line
from evals.sample import load_sample_profile

EXAMPLES = Path("web/content/examples")


def load(path: Path) -> Example:
    return Example.model_validate_json(path.read_text(encoding="utf-8"))


def check(example: Example, line: ExampleLine, text: str) -> tuple[Rejection, ...]:
    """What the rules say of `text` in the place of that line."""
    sample = load_sample_profile(PROFILE_FILES[DemoProfile(example.profile)])
    required = (
        Technology(name=name)
        for requirement in example.requirements
        for name in requirement.technologies
    )
    return validate_cv_line(
        DraftLine(
            section=line.section, text=text, fact_ids=line.fact_ids, variant_ids=line.variant_ids
        ),
        list(sample.facts.values()),
        known_technologies=(*sample.technologies, *required),
        variants=sample.variants,
        language=example.language,
        role_text=sample.role_text(line.section, example.role, example.language),
    )


def test_every_recorded_line_passes_the_rules() -> None:
    paths = sorted(EXAMPLES.glob("*.json"))
    assert len(paths) >= 6
    for path in paths:
        example = load(path)
        for line in example.lines:
            assert check(example, line, line.text) == (), line.text


def test_a_changed_number_is_found() -> None:
    example = load(EXAMPLES / "senior-backend--backend-engineer.json")
    line = next(
        line
        for line in example.lines
        if line.section == "experience" and "400,000" in line.approved_text
    )
    text = line.approved_text.replace("400,000", "500,000")
    assert LineRule.NUMBERS in [rejection.rule for rejection in check(example, line, text)]


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.json")), ids=lambda path: path.stem)
def test_the_pdfs_are_the_ones_of_the_current_templates(path: Path, tmp_path: Path) -> None:
    """If it fails after a change in a template: `uv run python -m copilot.demo.render`."""
    example = load(path)
    made = {pdf.name: pdf.read_bytes() for pdf in write_pdfs(example, tmp_path).iterdir()}
    folder = Path("web/public/examples") / example.id
    saved = {pdf.name: pdf.read_bytes() for pdf in folder.iterdir()}
    assert len(made) == 30
    assert sorted(saved) == sorted(made)
    # Only the names in the message: a PDF is not readable there.
    assert [name for name in made if made[name] != saved[name]] == []


@pytest.mark.parametrize("template", Template)
@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.json")), ids=lambda path: path.stem)
def test_an_example_keeps_its_pages_in_every_design(path: Path, template: Template) -> None:
    """The pipeline shortened the lines for that number of pages."""
    example = load(path)
    pages = len(PdfReader(BytesIO(render_example(example, template))).pages)
    assert pages == (2 if example.profile == "ai-engineer" else 1)
