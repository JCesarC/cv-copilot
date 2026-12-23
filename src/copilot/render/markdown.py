"""Write a CV as Markdown, with the same layout as a base CV so that the two can be compared."""

import re

from copilot.domain import Contact, Section
from copilot.render.document import CVDocument, CVItem, CVJob

# Only what would change how the text reads. An underscore inside a word is literal in CommonMark,
# and escaping every symbol would fill the diff against the base CV with noise.
_SPECIAL = re.compile(r"[\\`*~\[<]|(?<![^\W_])_|_(?![^\W_])")
_BLOCK_START = re.compile(r"^(?:(#{1,6}|[-+>])|(\d+)([.)]))(?=\s|$)")


def render_markdown(document: CVDocument, contact: Contact) -> str:
    """The result holds contact details: store it, but never put it in a prompt."""
    details = [
        *(_escape(text) for text in (contact.email, contact.phone, contact.location) if text),
        *(f"[{_escape(link.label)}]({link.url})" for link in contact.links),
    ]
    blocks = [f"# {_escape(contact.full_name)}", " | ".join(details)]
    for section in document.sections:
        blocks.append(f"## {section.heading}")
        for job in section.jobs:
            blocks += [f"### {_job_heading(job)}", _bullets(job.items)]
        if section.kind is Section.SUMMARY:
            blocks += [_escape(item.text) for item in section.items]
        elif section.items:
            blocks.append(_bullets(section.items))
    return "\n\n".join(blocks) + "\n"


def _job_heading(job: CVJob) -> str:
    name = ", ".join(_escape(part) for part in (job.title, job.organization) if part)
    return f"{name} ({job.period})" if name else job.period


def _bullets(items: tuple[CVItem, ...]) -> str:
    return "\n".join(
        f"- {_escape(item.text)}" + (f" ({item.period})" if item.period else "") for item in items
    )


def _escape(text: str) -> str:
    escaped = _SPECIAL.sub(r"\\\g<0>", text)
    return _BLOCK_START.sub(
        lambda match: f"\\{match[1]}" if match[1] else f"{match[2]}\\{match[3]}", escaped
    )
