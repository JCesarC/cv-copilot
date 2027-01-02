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

- [x] `sidebar` is read as name, headline, contact, skills, education, certifications, languages, summary, experience, projects
- [x] `editorial` is read as name, headline, contact, summary, experience, projects, skills, education, certifications, languages
- [x] In both, every text of the document is whole, also the links and a word with a hyphen such as "scikit-learn" in the narrow column
- [x] The tests that do not depend on the order pass with both
- [x] Each example has the same pages in both as in `backend`
- [x] The PDFs of `backend`, `classic`, `banner` and `playful` keep their bytes
- [x] The wheel has the fonts and their licenses
- [x] The full check passes

## Not in this task

The site (T-18). Levels of a skill, icons and photos.

## For the owner

Nothing.

## Report (executor)

- `sidebar` and `editorial` are templates, each one in six palettes, with Lato and Poppins in `src/copilot/render/fonts/` and their licenses.
- Full check with the database: lint, formatting, types and the four commands of the site pass; 911 tests passed and 23 were skipped, which need the real embedding model.
- Checked by hand: for the six examples, the PDFs of the other four designs have the same bytes as on the main branch, and the wheel has the fonts and the licenses.
- The test of the order was tried against two broken designs, in a copy: one that mixes the columns and one without the headline. It failed for both, as it should.
- The coordinator gave the templates and the fonts, and corrected the test of the order, which asked for the heading of the languages in a CV without languages.
- The local model wrote the rest. Its report said that every test passed, and two failed when the coordinator ran them. Another session reviewed the work and found that no test checked the headline: corrected.
- Doubt: the text was read with one parser, `pypdf`. Another ATS can mix the columns, and T-18 says so on the site.
