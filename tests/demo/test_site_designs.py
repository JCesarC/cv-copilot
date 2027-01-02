"""The site offers the designs and the palettes that the renderer has."""

import re
from pathlib import Path

from copilot.render import Palette
from copilot.render.palettes import COLORS
from copilot.render.pdf import FIRST_PALETTES, TWO_COLUMNS

SITE = Path("web/src/designs.ts").read_text(encoding="utf-8")


def test_the_site_has_every_design() -> None:
    found = re.findall(r'id: "(\w+)", name: "\w+", columns: (\d), palette: "(\w+)"', SITE)
    assert found == [
        (str(template), "2" if template in TWO_COLUMNS else "1", str(palette))
        for template, palette in FIRST_PALETTES.items()
    ]


def test_the_site_has_every_palette() -> None:
    found = re.findall(r'id: "(\w+)", name: "\w+", color: "(#\w+)", side: "(#\w+)"', SITE)
    assert found == [
        (str(palette), COLORS[palette].accent, COLORS[palette].side) for palette in Palette
    ]
