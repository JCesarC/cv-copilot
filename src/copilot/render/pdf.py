"""Render a CV as PDF with Typst, inside this process and without network access."""

import json
from enum import StrEnum
from pathlib import Path
from typing import Any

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
    try:
        pdf = typst.compile(
            _TEMPLATES / f"{template}.typ",
            format="pdf",
            pdf_standards="ua-1",
            **_options(document, contact),
        )
    except typst.TypstError as error:
        raise RenderError(f"Typst could not render the CV: {error.message}") from error
    if not isinstance(pdf, bytes):
        raise RenderError("Typst did not return a PDF")
    return pdf


def count_pages(
    document: CVDocument, contact: Contact, template: Template = Template.BACKEND
) -> int:
    """How many pages `render_pdf` gives, in a few milliseconds and without reading a PDF."""
    try:
        # As images, Typst returns one file for each page, and only the file if there is just one.
        pages = typst.compile(
            _TEMPLATES / f"{template}.typ", format="svg", **_options(document, contact)
        )
    except typst.TypstError as error:
        raise RenderError(f"Typst could not lay out the CV: {error.message}") from error
    return len(pages) if isinstance(pages, list) else 1


def _options(document: CVDocument, contact: Contact) -> dict[str, Any]:
    data = {
        "contact": contact.model_dump(mode="json"),
        "document": document.model_dump(mode="json"),
    }
    return {
        "root": _TEMPLATES,
        # Only the fonts that come with the package, so that a Mac and CI agree.
        "ignore_system_fonts": True,
        # As JSON strings, which Typst prints as they are: "#" or "*" in a fact is never code.
        "sys_inputs": {"cv": json.dumps(data)},
    }
