"""ATS readability: a parser must recover the text of the PDF, in order (docs/spec.md, section 9).

pypdf reads the PDF, not Typst, so the check does not trust the program that wrote it.
"""

from io import BytesIO
from pathlib import Path

import pytest
from cv_factories import CONTACT, FACTS, LATENCY, LINES_EN, LINES_ES, VARIANTS_ES, line
from pypdf import PdfReader

from copilot.domain import Contact, Language, Section
from copilot.render import (
    CVDocument,
    RenderError,
    Template,
    build_document,
    count_pages,
    render_pdf,
)
from copilot.render.document import CVSection
from copilot.render.pdf import TWO_COLUMNS

ENGLISH = build_document(LINES_EN, FACTS, language=Language.EN)
SPANISH = build_document(LINES_ES, FACTS, language=Language.ES, variants=VARIANTS_ES)
SPANISH_COMPLETE = SPANISH.model_copy(
    update={"headline": "Ingeniera Backend", "spoken_languages": ("Inglés: nativo",)}
)
ONE_COLUMN = [template for template in Template if template not in TWO_COLUMNS]


def extract_text(pdf: bytes) -> str:
    text = " ".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
    return " ".join(text.split())


def section_texts(section: CVSection) -> list[str]:
    texts = [section.heading]
    for entry in section.entries:
        texts += [text for text in (entry.title, entry.organization, entry.period) if text]
        texts += [item.text for item in entry.items]
    for item in section.items:
        texts += [f"{item.label}: {item.text}"] if item.label else [item.text]
        texts += [item.period] if item.period else []
    return texts


def expected_texts(document: CVDocument, contact: Contact) -> list[str]:
    """Every text of the CV in reading order, without its formatting."""
    texts = [contact.full_name]
    texts += [document.headline] if document.headline else []
    texts.append(contact.email)
    texts += [text for text in (contact.phone, contact.location) if text]
    texts += [f"{link.label}: {link.url.host}{link.url.path}" for link in contact.links]
    texts += document.spoken_languages
    for section in document.sections:
        texts += section_texts(section)
    return texts


@pytest.mark.parametrize("template", ONE_COLUMN)
@pytest.mark.parametrize("document", [ENGLISH, SPANISH], ids=["en", "es"])
def test_all_the_text_can_be_extracted_in_reading_order(
    document: CVDocument, template: Template, tmp_path: Path
) -> None:
    pdf = render_pdf(document, CONTACT, template)
    # Not needed by the test: it lets a person look at the result (see --basetemp in pytest).
    (tmp_path / f"cv-{document.language}.pdf").write_bytes(pdf)

    text = extract_text(pdf)

    position = 0
    for expected in expected_texts(document, CONTACT):
        found = text.find(expected, position)
        assert found >= 0, f"{expected!r} is missing or out of order in: {text}"
        position = found + len(expected)


@pytest.mark.parametrize("template", Template)
def test_a_long_cv_keeps_its_text_across_pages(template: Template) -> None:
    lines = [
        line(Section.EXPERIENCE, f"Achievement number {number} of a very long career", LATENCY)
        for number in range(1, 121)
    ]
    document = build_document(lines, FACTS, language=Language.EN)

    pdf = render_pdf(document, CONTACT, template)

    assert len(PdfReader(BytesIO(pdf)).pages) > 1
    text = extract_text(pdf)
    assert all(line.text in text for line in lines)


@pytest.mark.parametrize("template", Template)
def test_a_text_that_fills_the_line_does_not_mix_with_its_dates(template: Template) -> None:
    long = "Example Certified Cloud Architect, " + "with a very long official name, " * 4 + "end"
    certificate = next(line for line in LINES_EN if line.section == Section.CREDENTIALS)
    document = build_document(
        [certificate.model_copy(update={"text": long})], FACTS, language=Language.EN
    )

    text = extract_text(render_pdf(document, CONTACT, template))

    assert f"{long} May 2024, valid until May 2027" in text


def test_text_is_never_read_as_typst_code() -> None:
    text = '#panic("no") $x$ *bold* _it_ [a] <b> @c \\ "quoted" // done'
    document = build_document([line(Section.SKILLS, text, LATENCY)], FACTS, language=Language.EN)

    assert text in extract_text(render_pdf(document, CONTACT))


def test_a_character_that_the_font_cannot_draw_is_an_error() -> None:
    document = build_document(
        [line(Section.SKILLS, "Rockets 🚀", LATENCY)], FACTS, language=Language.EN
    )

    with pytest.raises(RenderError, match="could not be displayed"):
        render_pdf(document, CONTACT)


def test_the_same_cv_gives_the_same_bytes() -> None:
    assert render_pdf(ENGLISH, CONTACT) == render_pdf(ENGLISH, CONTACT)


def test_metadata_has_the_name_and_the_language() -> None:
    reader = PdfReader(BytesIO(render_pdf(SPANISH, CONTACT)))

    assert reader.metadata is not None
    assert reader.metadata.title == "Ada Example - CV"
    assert str(reader.root_object["/Lang"]) == "es"


def test_optional_contact_details_can_be_missing() -> None:
    contact = Contact(full_name="Ada Example", email="ada@example.com")

    text = extract_text(render_pdf(ENGLISH, contact))

    assert text.startswith("Ada Example ada@example.com English: professional")


def test_the_headline_is_read_right_after_the_name() -> None:
    headline = line(Section.HEADLINE, "Backend Engineer", LATENCY)
    document = build_document([*LINES_EN, headline], FACTS, language=Language.EN)

    text = extract_text(render_pdf(document, CONTACT))

    assert text.startswith("Ada Example Backend Engineer ada@example.com")


@pytest.mark.parametrize("template", Template)
@pytest.mark.parametrize("length", [1, 40, 120])
def test_the_page_count_is_the_one_of_the_pdf(template: Template, length: int) -> None:
    lines = [
        line(Section.EXPERIENCE, f"Achievement number {number} of a long career", LATENCY)
        for number in range(length)
    ]
    document = build_document(lines, FACTS, language=Language.EN)

    pdf = PdfReader(BytesIO(render_pdf(document, CONTACT, template)))

    assert count_pages(document, CONTACT, template) == len(pdf.pages)


@pytest.mark.parametrize("template", ONE_COLUMN)
def test_a_parser_recovers_the_skill_groups_on_one_page(template: Template) -> None:
    pdf = render_pdf(ENGLISH, CONTACT, template)

    assert (
        "Skills Languages: Python Backend: FastAPI, Django Databases: PostgreSQL "
        "Cloud & DevOps: Amazon SQS Experience"
    ) in extract_text(pdf)
    assert count_pages(ENGLISH, CONTACT, template) == 1


def texts_in_two_columns(document: CVDocument, template: Template) -> list[str]:
    """Every text of the CV in the order of a design with two columns."""
    spanish = document.language is Language.ES
    # Jobs, projects and the summary go in the main column.
    main: list[str] = []
    side: list[str] = []
    for section in document.sections:
        is_main = bool(section.entries) or section.kind is Section.SUMMARY
        (main if is_main else side).extend(section_texts(section))
    if document.spoken_languages:
        side += ["Idiomas" if spanish else "Languages", *document.spoken_languages]
    header = [CONTACT.full_name, *([document.headline] if document.headline else [])]
    details = [text for text in (CONTACT.email, CONTACT.phone, CONTACT.location) if text]
    links = ["GitHub: example.com/ada/code", "LinkedIn: example.com/ada/profile"]
    if template is Template.SIDEBAR:
        heading = "Contacto" if spanish else "Contact"
        return [*header, heading, *details, *links, *side, *main]
    return [*header, *details, *links, *main, *side]


@pytest.mark.parametrize("template", sorted(TWO_COLUMNS))
@pytest.mark.parametrize(
    "document", [ENGLISH, SPANISH, SPANISH_COMPLETE], ids=["en", "es", "es-all"]
)
def test_each_column_is_read_whole(document: CVDocument, template: Template) -> None:
    text = extract_text(render_pdf(document, CONTACT, template))

    position = 0
    for expected in texts_in_two_columns(document, template):
        found = text.find(expected, position)
        assert found >= 0, f"{expected!r} is missing or out of order in: {text}"
        position = found + len(expected)


@pytest.mark.parametrize("template", sorted(TWO_COLUMNS))
def test_a_word_with_a_hyphen_stays_whole_in_the_narrow_column(template: Template) -> None:
    # One more letter each time, so that the word falls on the end of a line.
    for length in range(1, 30):
        skill = f"{'a' * length} scikit-learn"
        document = build_document(
            [line(Section.SKILLS, skill, LATENCY)], FACTS, language=Language.EN
        )
        assert "scikit-learn" in extract_text(render_pdf(document, CONTACT, template))
