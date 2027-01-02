"""Render accepted CV lines as Markdown and PDF (docs/spec.md, section 6)."""

from copilot.render.document import CVDocument, RenderError, build_document
from copilot.render.markdown import render_markdown
from copilot.render.palettes import Palette
from copilot.render.pdf import Template, count_pages, render_pdf

__all__ = [
    "CVDocument",
    "Palette",
    "RenderError",
    "Template",
    "build_document",
    "count_pages",
    "render_markdown",
    "render_pdf",
]
