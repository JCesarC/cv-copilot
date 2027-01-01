# T-16: Redesign the PDF of the CV

Branch: `feat/m3-cv-redesign`
Needs: T-13 merged. It goes before T-15
Covers: section 9, "ATS readability checks (text extractable from the PDF, single column, standard headings)". The redesign was asked by the owner on 2027-01-01

## Goal

The CV looks attractive at first sight, and an ATS still reads it in order. The recorded examples show the new design without running a model again.

## Read first

- `src/copilot/render/templates/backend.typ` and `src/copilot/render/pdf.py`
- `tests/render/test_pdf.py`
- `tests/demo/test_recorded_examples.py`
- `src/copilot/demo/example.py`

## Change

**Part 1, the examples follow the template:**

- `src/copilot/demo/render.py`, with `render_example(example: Example) -> bytes`. It builds the document from the lines of the JSON and the facts of the profile file, and renders it. The coordinator tried this on 2027-01-01 with the current template: the six PDFs came out equal byte for byte, with no database and no model.
- `python -m copilot.demo.render` writes `web/public/examples/<id>.pdf` for every JSON. It never changes a JSON.
- `tests/demo/test_recorded_examples.py`: each PDF is equal to `render_example` of its JSON. From then on, a change of the template that forgets the examples fails.

The code in `src/` does not import `evals/`, and rendering needs the facts of a profile file without a database. So `SampleProfile` and the body of `load_sample_profile` move from `evals/sample.py` to `src/copilot/demo/sample.py`, as `load_profile(path, verified_at)`. `evals/sample.py` calls it, and nothing that the evals measure changes.

**Part 2, the proposals:** the coordinator makes two or three designs outside the repository, renders them with the same two examples (one page and two pages) and shows the PDFs to the owner, who picks one.

**Part 3, the design:** the chosen one replaces the content of `backend.typ`, and the command of part 1 writes the six PDFs again.

What can change: type, sizes, weights, colors, lines, spaces, and how the header is arranged. What cannot:

- One column, the same order of reading, the standard headings, and no tables, photos, icons or charts.
- Only the fonts that come with the `typst` package: `ignore_system_fonts` stays.
- PDF/UA-1, no ligatures and no hyphenation.
- The text against its background has a contrast of at least 4.5 to 1.
- `Template` keeps its only member, and the Markdown does not change.

## New dependencies

None.

## Done when

- [ ] Before the design changes, `render_example` gives the same bytes as the six PDFs that are in the repository
- [ ] Each example keeps its pages: 2 for both of `ai-engineer`, 1 for the other four. The pipeline decides which lines to shorten from the number of pages, so another number means that a real run would be different
- [ ] `test_only_the_long_career_needs_shorter_lines` passes without a change
- [ ] Every test of `tests/render/test_pdf.py` passes without a change to an expected value
- [ ] No JSON of `web/content/examples/` changes
- [ ] The full check passes

If a design cannot keep the pages, it is not valid. Do not change the limits of the pipeline.

## Not in this task

Another template or a choice of designs, the design of the site, the texts of the profiles, and any run that calls a model.

Later, with the approval of the owner because it costs money: in the profiles `junior-full-stack` and `ai-engineer`, English as the native language and Spanish as fluent. Their four examples are recorded again, about US$0.21 (from `docs/costs.md`). The evals do not use those profiles.

## For the owner

Before part 3: pick one of the designs. At the end: open the six PDFs, on a screen and printed in black and white.

## Report (executor)

_What changed, output summary of the check, doubts, anything left out._
