"""Render accepted CV lines as Markdown and PDF (docs/spec.md, section 6)."""

from copilot.render.document import CVDocument, RenderError, build_document
from copilot.render.markdown import render_markdown
from copilot.render.pdf import Template, render_pdf

__all__ = [
    "CVDocument",
    "RenderError",
    "Template",
    "build_document",
    "render_markdown",
    "render_pdf",
]
