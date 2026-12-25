from textwrap import dedent

import pytest
from cv_factories import CONTACT, FACTS, LATENCY, LINES_EN, LINES_ES, VARIANTS_ES, line

from copilot.domain import Contact, Language, Section
from copilot.render import build_document, render_markdown


def test_english_cv() -> None:
    document = build_document(LINES_EN, FACTS, language=Language.EN)

    assert render_markdown(document, CONTACT) == dedent(
        """\
        # Ada Example

        ada@example.com | +1 555 0100 | Springfield (remote) | \
[GitHub](https://example.com/ada/code) | [LinkedIn](https://example.com/ada/profile)

        English: professional working proficiency

        ## Summary

        Backend engineer who builds and operates Python services on PostgreSQL.

        ## Skills

        **Languages:** Python

        **Backend:** FastAPI, Django

        **Databases:** PostgreSQL

        **Cloud & DevOps:** Amazon SQS

        ## Experience

        ### Senior Backend Engineer, Acme Robotics (March 2022 – Present)

        - Cut the p95 latency of the orders API from 800 ms to 200 ms by rewriting its \
PostgreSQL queries and indexes.
        - Designed an event pipeline on Amazon SQS that processes 400,000 messages a day, \
with idempotent consumers and dead-letter queues for efficient, offline-safe workflows.

        ### Backend Developer, Example Logistics (June 2019 – February 2022)

        - Maintained the REST integrations with 5 shipping carriers in Python and Django.

        ## Projects

        ### Trail Alerts (2016 – 2019)

        - Built a web service that sends storm alerts.

        ## Education

        - BSc in Computer Science, Example State University (2015 – 2019)

        ## Certifications and courses

        - Example Certified Cloud Architect, Example Cloud Institute \
(May 2024, valid until May 2027)
        """  # noqa: RUF001
    )


def test_spanish_cv() -> None:
    document = build_document(LINES_ES, FACTS, language=Language.ES, variants=VARIANTS_ES)
    markdown = render_markdown(document, CONTACT)

    assert (
        "### Ingeniera Backend Senior, Acme Robotics (marzo de 2022 – actualidad)"  # noqa: RUF001
        in markdown
    )
    assert "(mayo de 2024, válida hasta mayo de 2027)" in markdown


def test_optional_contact_details_can_be_missing() -> None:
    contact = Contact(full_name="Ada Example", email="ada@example.com")
    document = build_document(LINES_EN, FACTS, language=Language.EN)

    assert render_markdown(document, contact).startswith(
        "# Ada Example\n\nada@example.com\n\nEnglish: professional working proficiency\n\n"
    )


@pytest.mark.parametrize(
    ("text", "escaped"),
    [
        ("Moved 40% of C# and C++ code to snake_case", None),
        ("From ~800 ms to ~200 ms", r"From \~800 ms to \~200 ms"),
        ("Used *args, __init__ and `make`", r"Used \*args, \_\_init\_\_ and \`make\`"),
        ("Read <data> and [notes](x)", r"Read \<data> and \[notes](x)"),
        ("# is not a heading", r"\# is not a heading"),
        ("2024. A year to remember", r"2024\. A year to remember"),
    ],
)
def test_text_is_escaped_only_where_markdown_would_change_it(
    text: str, escaped: str | None
) -> None:
    document = build_document([line(Section.SKILLS, text, LATENCY)], FACTS, language=Language.EN)

    assert f"- {escaped or text}\n" in render_markdown(document, CONTACT)


def test_the_headline_goes_under_the_name() -> None:
    headline = line(Section.HEADLINE, "Backend Engineer", LATENCY)
    document = build_document([*LINES_EN, headline], FACTS, language=Language.EN)

    assert document.headline == "Backend Engineer"
    assert render_markdown(document, CONTACT).startswith(
        "# Ada Example\n\nBackend Engineer\n\nada@example.com | "
    )
