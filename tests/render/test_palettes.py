"""The palettes give the designs their colors, without moving the text (docs/adr/0028)."""

from io import BytesIO

import pytest
from cv_factories import CONTACT, FACTS, LINES_EN
from pypdf import PdfReader

from copilot.domain import Language
from copilot.render import Palette, Template, build_document, render_pdf
from copilot.render.palettes import COLORS
from copilot.render.pdf import FIRST_PALETTES

DOCUMENT = build_document(LINES_EN, FACTS, language=Language.EN)


def luminance(color: str) -> float:
    channels = [int(color[offset : offset + 2], 16) / 255 for offset in (1, 3, 5)]
    linear = [
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(color_a: str, color_b: str) -> float:
    lighter = max(luminance(color_a), luminance(color_b))
    darker = min(luminance(color_a), luminance(color_b))
    return (lighter + 0.05) / (darker + 0.05)


def page_texts(pdf: bytes) -> list[str]:
    return [page.extract_text() for page in PdfReader(BytesIO(pdf)).pages]


def test_the_contrast_function_follows_wcag() -> None:
    assert contrast("#ffffff", "#000000") == pytest.approx(21)


@pytest.mark.parametrize("palette", Palette)
def test_every_text_can_be_read(palette: Palette) -> None:
    colors = COLORS[palette]

    assert contrast("#ffffff", colors.accent) >= 4.5
    assert contrast(colors.accent, colors.tint) >= 4.5
    assert contrast(colors.pop2, colors.accent) >= 4.5
    assert contrast("#4a4a4a", colors.side) >= 4.5


@pytest.mark.parametrize("template", list(FIRST_PALETTES))
def test_a_palette_changes_the_color_and_not_the_text(template: Template) -> None:
    teal = render_pdf(DOCUMENT, CONTACT, template, Palette.TEAL)
    coral = render_pdf(DOCUMENT, CONTACT, template, Palette.CORAL)

    assert teal != coral
    assert page_texts(teal) == page_texts(coral)


@pytest.mark.parametrize(("template", "palette"), list(FIRST_PALETTES.items()))
def test_without_a_palette_a_design_uses_its_first_one(
    template: Template, palette: Palette
) -> None:
    assert render_pdf(DOCUMENT, CONTACT, template) == render_pdf(
        DOCUMENT, CONTACT, template, palette
    )


def test_backend_has_no_palettes() -> None:
    with pytest.raises(ValueError, match="no palettes"):
        render_pdf(DOCUMENT, CONTACT, Template.BACKEND, Palette.TEAL)
