from copilot.applications.diff import Change, CVDiff, compare, describe_diff, read_passages
from evals.posting_analysis import ROOT

BASE = (ROOT / "data" / "sample" / "base-cv.en.md").read_text(encoding="utf-8")
TWO_JOBS = """\
# Ada Example

## Experience

### Engineer, Acme (2022 to present)

- Reduced the build time by 40%.
- Shared the on-call rotation.

### Developer, Globex (2019 to 2021)

- Shared the on-call rotation.
"""


def changes(diff: CVDiff) -> dict[str, Change]:
    return {item.passage.text: item.change for item in diff.passages}


def one(diff: CVDiff, start: str) -> tuple[Change, str | None, bool]:
    (item,) = (item for item in diff.passages if item.passage.text.startswith(start))
    return item.change, item.base.text if item.base else None, item.moved


def test_a_cv_is_equal_to_itself() -> None:
    diff = compare(BASE, BASE)

    assert set(changes(diff).values()) == {Change.SAME}
    assert diff.left_out == ()


def test_passages_know_their_section_and_their_job() -> None:
    name, section_entry, first, *_ = read_passages(TWO_JOBS)

    assert (name.text, name.section, name.is_entry) == ("Ada Example", None, False)
    assert (section_entry.section, section_entry.is_entry) == ("Experience", True)
    assert first.entry == "Engineer, Acme (2022 to present)"


def test_moving_lines_and_jobs_is_not_a_change() -> None:
    reordered = """\
# Ada Example

## Experience

### Developer, Globex (2019 to 2021)

- Shared the on-call rotation.

### Engineer, Acme (2022 to present)

- Shared the on-call rotation.
- Reduced the build time by 40%.
"""

    diff = compare(TWO_JOBS, reordered)

    assert set(changes(diff).values()) == {Change.SAME}
    assert diff.left_out == ()


def test_a_line_under_another_job_is_a_change() -> None:
    # The words are the same, and the claim is not: somebody else would have paid for that work.
    moved = """\
# Ada Example

## Experience

### Engineer, Acme (2022 to present)

- Shared the on-call rotation.

### Developer, Globex (2019 to 2021)

- Reduced the build time by 40%.
"""

    diff = compare(TWO_JOBS, moved)

    change, base, was_moved = one(diff, "Reduced")
    assert (change, base, was_moved) == (Change.CHANGED, "Reduced the build time by 40%.", True)
    assert "was under: Engineer, Acme (2022 to present)" in "\n".join(describe_diff(diff))


def test_every_difference_in_a_claim_is_shown() -> None:
    for old, new in (
        ("40%", "45%"),
        ("40%", "40"),
        ("Reduced", "Led"),
        ("the build", "the C++ build"),
    ):
        diff = compare(TWO_JOBS, TWO_JOBS.replace(old, new))

        assert diff.count(Change.CHANGED) == 1, (old, new)


def test_the_way_to_write_a_line_is_not_a_change() -> None:
    diff = compare(
        TWO_JOBS,
        "# ADA EXAMPLE\n\n## Experience\n\n### Engineer, Acme (2022 \u2013 Present)\n\n"
        "* **Reduced** the build\n  time by 40%\n* Shared the on\\-call rotation\n\n"
        "### Developer, Globex (2019-2021)\n\n1. Shared the on-call rotation.\n",
    )

    assert set(changes(diff).values()) == {Change.SAME}


def test_unrelated_lines_are_new_and_left_out() -> None:
    diff = compare(TWO_JOBS, TWO_JOBS.replace("Reduced the build time by 40%.", "Wrote a parser."))

    assert one(diff, "Wrote") == (Change.NEW, None, False)
    assert [passage.text for passage in diff.left_out] == ["Reduced the build time by 40%."]
    text = "\n".join(describe_diff(diff))
    assert "+ Wrote a parser." in text
    assert "- Reduced the build time by 40%.  [Experience / Engineer, Acme" in text


def test_a_job_that_is_missing_is_left_out_with_its_lines() -> None:
    diff = compare(TWO_JOBS, TWO_JOBS[: TWO_JOBS.index("### Developer")])

    assert [passage.text for passage in diff.left_out] == [
        "Developer, Globex (2019 to 2021)",
        "Shared the on-call rotation.",
    ]


def test_contact_details_only_compare_with_contact_details() -> None:
    base = "# Ada Example\n\nada@example.com | Springfield\n\n## Languages\n\n- English\n"

    diff = compare(base, base.replace("Springfield", "Shelbyville"))

    assert one(diff, "ada@") == (Change.CHANGED, "ada@example.com | Springfield", False)


def test_without_a_base_cv_everything_is_new() -> None:
    diff = compare(None, BASE)

    assert set(changes(diff).values()) == {Change.NEW}
    assert diff.left_out == ()


def test_a_link_is_compared_with_its_address() -> None:
    base = "# Ada\n\n[GitHub](https://example.com/ada)\n"

    assert compare(base, base).count(Change.CHANGED) == 0
    assert compare(base, base.replace("com/ada", "com/bob")).count(Change.CHANGED) == 1


def test_a_document_without_headings_is_only_text() -> None:
    assert [passage.section for passage in read_passages("Ada Example\n\n**Experience**")] == [
        None,
        None,
    ]


def test_sections_can_use_any_level_of_heading() -> None:
    base = "## Experience\n\n#### Engineer, Acme (2022)\n\n- Wrote a parser.\n"

    entry, line = read_passages(base)

    assert (entry.section, entry.is_entry) == ("Experience", True)
    assert (line.section, line.entry) == ("Experience", "Engineer, Acme (2022)")
