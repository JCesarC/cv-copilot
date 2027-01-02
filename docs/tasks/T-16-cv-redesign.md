# T-16: Add the designs with one column and the palettes

Branch: `feat/m3-cv-redesign`
Needs: T-13 merged
Covers: section 9, "ATS readability checks (text extractable from the PDF, single column, standard headings)". The owner asked for the redesign and approved the designs and the palettes on 2027-01-01

## Goal

`classic`, `banner` and `playful` exist as templates, in six palettes, and an ATS still reads them in order.

## Read first

- `docs/adr/0028-five-designs-and-fixed-palettes.md`
- `src/copilot/render/pdf.py` and `src/copilot/render/templates/backend.typ`
- `tests/render/test_pdf.py` and `tests/demo/test_recorded_examples.py`

## Change

**Part 1, the PDFs of the examples can be made again.** `SampleProfile` and the body of `load_sample_profile` move from `evals/sample.py` to `src/copilot/demo/sample.py`, as `load_profile(path, verified_at)`, because `src/` does not import `evals/`. `src/copilot/demo/render.py` has `render_example(example)`, and `python -m copilot.demo.render` writes the PDFs. A test compares each PDF with its JSON.

**Part 2, the designs.** The coordinator gives the three `.typ` files that the owner saw.

- `src/copilot/render/palettes.py`: `Palette(StrEnum)` and the colors of each one: `accent`, `tint`, `side`, `pop` and `pop2`.

  | Palette | accent | tint | side | pop | pop2 |
  | --- | --- | --- | --- | --- | --- |
  | graphite | #333a44 | #eef0f3 | #cfd4db | #8fa3b8 | #d5dee8 |
  | teal | #0f4c5c | #e6f1f3 | #bfd8dd | #f28c5b | #ffc866 |
  | cobalt | #1d4ed8 | #e8effe | #c7d7fb | #38bdf8 | #fde68a |
  | emerald | #0b6b4f | #e5f5ee | #bfe3d3 | #a3d65c | #fbe38a |
  | coral | #b83a26 | #fdeeea | #f9d0c5 | #ffb199 | #ffe9c7 |
  | lime | #1f2420 | #effbd9 | #c8f27a | #a8e63a | #d9ff8f |

- `Template` gets `CLASSIC`, `BANNER` and `PLAYFUL`, and each one its first palette, as in the ADR.
- `render_pdf` gets `palette: Palette | None = None`. Without it, it uses the first one of the design. `count_pages` does not get it: the color never moves a text.

## New dependencies

None.

## Done when

- [ ] `render_example` gives the same bytes as the six PDFs in the repository, and `backend` does not change
- [ ] Every test of `tests/render/test_pdf.py` that takes a `Template` passes with the three new ones, without a change to an expected value
- [ ] Each example has the same pages in the three designs as in `backend`: 2 for both of `ai-engineer` and 1 for the other four
- [ ] In each palette, white on `accent`, `accent` on `tint`, `accent` on white, `pop2` on `accent` and #4a4a4a on `side` have a contrast of at least 4.5
- [ ] Two palettes of the same design give different bytes and the same text
- [ ] No JSON or PDF of the site changes
- [ ] The full check passes

## Not in this task

The designs with two columns (T-17), the site (T-18), and a palette option in the tool or in the database (M4).

Later, with the approval of the owner because it costs money: in the profiles `junior-full-stack` and `ai-engineer`, English as the native language and Spanish as fluent. Their four examples are recorded again, about US$0.21 (from `docs/costs.md`). The evals do not use those profiles.

## For the owner

Nothing before. At the end: generate nothing; the designs are seen on the site in T-18.

## Report (executor)

_What changed, output summary of the check, doubts, anything left out._
