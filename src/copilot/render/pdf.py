"""Render a CV as PDF with Typst, inside this process and without network access."""

import json
from enum import StrEnum
from pathlib import Path

import typst

from copilot.domain import Contact
from copilot.render.document import CVDocument, RenderError

_TEMPLATES = Path(__file__).parent / "templates"


class Template(StrEnum):
    """The role templates. Each one is `templates/<value>.typ`."""

    BACKEND = "backend"


def render_pdf(
    document: CVDocument, contact: Contact, template: Template = Template.BACKEND
) -> bytes:
    """The same input always gives the same bytes, on any machine.

    PDF/UA-1 is the accessibility standard. Typst enforces it: a character that the font cannot
    draw is an error, instead of an empty box in a CV that somebody already sent.
    """
    data = {
        "contact": contact.model_dump(mode="json"),
        "document": document.model_dump(mode="json"),
    }
    try:
        # Only the fonts that come with the package, so that a Mac and CI agree. The data goes in
        # as JSON strings, which Typst prints as they are: "#" or "*" in a fact is never code.
        pdf = typst.compile(
            _TEMPLATES / f"{template}.typ",
            root=_TEMPLATES,
            ignore_system_fonts=True,
            format="pdf",
            sys_inputs={"cv": json.dumps(data)},
            pdf_standards="ua-1",
        )
    except typst.TypstError as error:
        raise RenderError(f"Typst could not render the CV: {error.message}") from error
    if not isinstance(pdf, bytes):
        raise RenderError("Typst did not return a PDF")
    return pdf
