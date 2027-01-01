"""The fictional profiles of the demo: one database each, seeded from one profile file (ADR 0022).

The names come from this fixed list, never from a request or a command line of a visitor.
"""

from enum import StrEnum
from pathlib import Path


class DemoProfile(StrEnum):
    SENIOR_BACKEND = "senior-backend"
    JUNIOR_FULL_STACK = "junior-full-stack"
    AI_ENGINEER = "ai-engineer"


PROFILE_FILES: dict[DemoProfile, Path] = {
    DemoProfile.SENIOR_BACKEND: Path("data/sample/profile.toml"),
    DemoProfile.JUNIOR_FULL_STACK: Path("data/sample/junior-full-stack.toml"),
    DemoProfile.AI_ENGINEER: Path("data/sample/ai-engineer.toml"),
}
"""Relative to the folder of the repository, where the demo runs."""
