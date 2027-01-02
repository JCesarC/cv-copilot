"""The colors of the designs of a CV (docs/adr/0028-five-designs-and-fixed-palettes.md)."""

from dataclasses import dataclass
from enum import StrEnum


class Palette(StrEnum):
    GRAPHITE = "graphite"
    TEAL = "teal"
    COBALT = "cobalt"
    EMERALD = "emerald"
    CORAL = "coral"
    LIME = "lime"


@dataclass(frozen=True)
class Colors:
    """`accent` is the color of bands and headings, `tint` and `side` are backgrounds,
    and the others decorate."""

    accent: str
    tint: str
    side: str
    pop: str
    pop2: str


COLORS: dict[Palette, Colors] = {
    Palette.GRAPHITE: Colors("#333a44", "#eef0f3", "#cfd4db", "#8fa3b8", "#d5dee8"),
    Palette.TEAL: Colors("#0f4c5c", "#e6f1f3", "#bfd8dd", "#f28c5b", "#ffc866"),
    Palette.COBALT: Colors("#1d4ed8", "#e8effe", "#c7d7fb", "#38bdf8", "#fde68a"),
    Palette.EMERALD: Colors("#0b6b4f", "#e5f5ee", "#bfe3d3", "#a3d65c", "#fbe38a"),
    Palette.CORAL: Colors("#b83a26", "#fdeeea", "#f9d0c5", "#ffb199", "#ffe9c7"),
    Palette.LIME: Colors("#1f2420", "#effbd9", "#c8f27a", "#a8e63a", "#d9ff8f"),
}
