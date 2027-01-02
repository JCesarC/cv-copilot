# T-17: Add the designs with two columns

Branch: `feat/m3-two-column-designs`
Needs: T-16 merged
Covers: section 9, "ATS readability checks", for the two visual designs of ADR 0028

## Goal

`sidebar` and `editorial` exist as templates, with their fonts, and a parser reads each column whole.

## Read first

- `docs/adr/0028-five-designs-and-fixed-palettes.md`
- `src/copilot/render/pdf.py`, `src/copilot/render/palettes.py` and `src/copilot/render/templates/playful.typ`
- `tests/render/test_pdf.py`

## Change

- `src/copilot/render/fonts/`: Lato (Regular, Italic, Bold) and Poppins (Light, SemiBold, Bold), each with its `OFL.txt`. Only the files that a template uses. `_options` gives the folder in `font_paths`, and `ignore_system_fonts` stays.
- `templates/sidebar.typ` and `templates/editorial.typ`. The coordinator gives both files.
- `Template` gets `SIDEBAR` and `EDITORIAL`. `TWO_COLUMNS` is the set of both.
- `tests/render/test_pdf.py`: the tests of the order with one column run for the templates that are not in `TWO_COLUMNS`. Their expected values do not change. New tests check the order of the other two.

## New dependencies

Two fonts, approved by the owner on 2027-01-01. No package.

## Done when

- [ ] `sidebar` is read as name, headline, contact, skills, education, certifications, languages, summary, experience, projects
- [ ] `editorial` is read as name, headline, contact, summary, experience, projects, skills, education, certifications, languages
- [ ] In both, every text of the document is whole, also the links and a word with a hyphen such as "scikit-learn" in the narrow column
- [ ] The tests that do not depend on the order pass with both
- [ ] Each example has the same pages in both as in `backend`
- [ ] The PDFs of `backend`, `classic`, `banner` and `playful` keep their bytes
- [ ] The wheel has the fonts and their licenses
- [ ] The full check passes

## Not in this task

The site (T-18). Levels of a skill, icons and photos.

## For the owner

Nothing.

## Report (executor)

_What changed, output summary of the check, doubts, anything left out._
