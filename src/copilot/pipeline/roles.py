"""Which role a posting is for, so that the CV opens with the right summary.

Plain words of the title instead of a model: the choice can be explained, and the maintainer sees it
and can change it. A wrong one costs a better opening, never a false claim, because every summary is
approved.
"""

import re

from copilot.domain import Role

# The first match wins. How somebody works goes before the field they work in: "Backend Engineer, AI
# Platform" is a backend position.
_WORDS = (
    (Role.FULL_STACK, r"full[\s-]?stack"),
    (Role.BACKEND, r"back[\s-]?end"),
    (
        Role.AI,
        r"ai|ia|ml|mlops|llms?|gen\s?ai|machine learning|artificial intelligence"
        r"|inteligencia artificial|aprendizaje automático",
    ),
    (
        Role.CLOUD,
        r"cloud|nube|devops|devsecops|sre|site reliability|platform|plataforma|infrastructure"
        r"|infraestructura|aws|azure|gcp|kubernetes",
    ),
)
_PATTERNS = tuple((role, re.compile(rf"\b(?:{words})\b", re.IGNORECASE)) for role, words in _WORDS)


def role_from_title(title: str | None) -> Role:
    """The role that the title names, or the general one."""
    return next((role for role, pattern in _PATTERNS if pattern.search(title or "")), Role.SOFTWARE)
