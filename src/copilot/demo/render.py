"""Render the PDFs of every recorded example again, from its JSON and its profile file.

It costs nothing: no model and no database. Run it after a change in the template of the CV:
`uv run python -m copilot.demo.render`.
"""

from pathlib import Path

from copilot.demo.example import Example
from copilot.demo.profiles import PROFILE_FILES, DemoProfile
from copilot.demo.sample import load_profile
from copilot.domain import Contact, DraftLine
from copilot.facts.profile_file import load_profile_file
from copilot.render import Palette, Template, build_document, render_pdf
from copilot.render.pdf import FIRST_PALETTES

EXAMPLES = Path("web/content/examples")
PDFS = Path("web/public/examples")


def render_example(
    example: Example, template: Template = Template.BACKEND, palette: Palette | None = None
) -> bytes:
    path = PROFILE_FILES[DemoProfile(example.profile)]
    contact = load_profile_file(path).profile
    if contact is None:
        raise ValueError(f"{path} has no [profile]")
    profile = load_profile(path, example.run.recorded_at)
    lines = [
        DraftLine(
            section=line.section,
            text=line.text,
            fact_ids=line.fact_ids,
            variant_ids=line.variant_ids,
        )
        for line in example.lines
    ]
    document = build_document(
        lines,
        profile.facts.values(),
        language=example.language,
        variants=profile.variants,
        technologies=profile.technologies,
    )
    return render_pdf(document, Contact.model_validate(contact.model_dump()), template, palette)


def write_pdfs(example: Example, folder: Path) -> Path:
    """Write the CV in every design and palette that the site offers, and return their folder."""
    pdfs = folder / example.id
    pdfs.mkdir(parents=True, exist_ok=True)
    for template in FIRST_PALETTES:
        for palette in Palette:
            pdf = render_example(example, template, palette)
            (pdfs / f"{template}-{palette}.pdf").write_bytes(pdf)
    return pdfs


def main() -> None:
    for path in sorted(EXAMPLES.glob("*.json")):
        example = Example.model_validate_json(path.read_text(encoding="utf-8"))
        print(write_pdfs(example, PDFS))


if __name__ == "__main__":
    main()
