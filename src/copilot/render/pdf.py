"""Render a CV as PDF with Typst, inside this process and without network access."""

import json
from dataclasses import asdict
from enum import StrEnum
from pathlib import Path
from typing import Any

import typst

from copilot.domain import Contact
from copilot.render.document import CVDocument, RenderError
from copilot.render.palettes import COLORS, Palette

_TEMPLATES = Path(__file__).parent / "templates"
_FONTS = Path(__file__).parent / "fonts"


class Template(StrEnum):
    """The designs of a CV. Each one is `templates/<value>.typ`."""

    BACKEND = "backend"
    CLASSIC = "classic"
    BANNER = "banner"
    PLAYFUL = "playful"
    SIDEBAR = "sidebar"
    EDITORIAL = "editorial"


# `backend` has its own color and no palettes.
FIRST_PALETTES: dict[Template, Palette] = {
    Template.CLASSIC: Palette.GRAPHITE,
    Template.BANNER: Palette.TEAL,
    Template.PLAYFUL: Palette.COBALT,
    Template.SIDEBAR: Palette.EMERALD,
    Template.EDITORIAL: Palette.CORAL,
}

# Visual designs. A parser reads each column whole, but an ATS can mix them (ADR 0028).
TWO_COLUMNS = frozenset({Template.SIDEBAR, Template.EDITORIAL})


def render_pdf(
    document: CVDocument,
    contact: Contact,
    template: Template = Template.BACKEND,
    palette: Palette | None = None,
) -> bytes:
    """The same input always gives the same bytes, on any machine.

    PDF/UA-1 is the accessibility standard. Typst enforces it: a character that the font cannot
    draw is an error, instead of an empty box in a CV that somebody already sent.

    Without a palette, a design uses its first one. `backend` has none, so there it is an error.
    """
    if palette is not None and template not in FIRST_PALETTES:
        raise ValueError(f"{template} has no palettes")
    try:
        pdf = typst.compile(
            _TEMPLATES / f"{template}.typ",
            format="pdf",
            pdf_standards="ua-1",
            **_options(document, contact, template, palette),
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
            _TEMPLATES / f"{template}.typ",
            format="svg",
            **_options(document, contact, template, None),
        )
    except typst.TypstError as error:
        raise RenderError(f"Typst could not lay out the CV: {error.message}") from error
    return len(pages) if isinstance(pages, list) else 1


def _options(
    document: CVDocument,
    contact: Contact,
    template: Template,
    palette: Palette | None,
) -> dict[str, Any]:
    data = {
        "contact": contact.model_dump(mode="json"),
        "document": document.model_dump(mode="json"),
    }
    sys_inputs = {"cv": json.dumps(data)}
    if template in FIRST_PALETTES:
        sys_inputs["palette"] = json.dumps(asdict(COLORS[palette or FIRST_PALETTES[template]]))
    return {
        "root": _TEMPLATES,
        "font_paths": [_FONTS],
        # Only the fonts of the package typst and the ones in `fonts/`, so that a Mac and CI agree.
        "ignore_system_fonts": True,
        # As JSON strings, which Typst prints as they are: "#" or "*" in a fact is never code.
        "sys_inputs": sys_inputs,
    }
