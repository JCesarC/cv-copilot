# T-18: Choose the design and the colors on the site

Branch: `feat/m3-design-picker`
Needs: T-11, T-14 and T-17 merged
Covers: the choice of design that the owner asked for on 2027-01-01 (ADR 0028)

## Goal

On the page of an example, a visitor chooses a design and a palette, sees that CV and downloads it.

## Read first

- `docs/adr/0028-five-designs-and-fixed-palettes.md`
- `src/copilot/demo/render.py` and `src/copilot/demo/record.py`
- `web/src/pages/ExamplePage.tsx` and its test

## Change

**Part 1, the files.**

- `src/copilot/demo/render.py`: `write_pdfs(example, folder)` writes `<folder>/<id>/<template>-<palette>.pdf` for the five designs of `FIRST_PALETTES` and the six palettes. `main()` calls it for every example.
- `src/copilot/demo/record.py` calls it too, in the place of copying the PDF of the run, and refuses to record when that folder exists.
- The six `web/public/examples/<id>.pdf` go away, and the 180 new ones come in.
- `tests/demo/test_recorded_examples.py` compares the 180 with what the current templates give. `tests/integration/test_demo_record.py` expects the 30 files of an example: this card changes that result on purpose.

**Part 2, the site.**

- `web/src/designs.ts`: the designs and the palettes with their names, the color of each palette, the first palette of each design, and the first design of each profile: `senior-backend` banner, `ai-engineer` classic and `junior-full-stack` playful.

  | Design | Name | Kind |
  | --- | --- | --- |
  | classic | Classic | One column, for an ATS |
  | banner | Banner | One column, for an ATS |
  | playful | Playful | One column, for an ATS |
  | sidebar | Sidebar | Two columns, visual: an ATS can mix them |
  | editorial | Editorial | Two columns, visual: an ATS can mix them |

- `web/src/DesignPicker.tsx`, with `{ example }`: two groups of radio buttons, each in a `<fieldset>`; the PDF in an `<iframe>` with a title; and the links to open and to download that file. A new design keeps the color that the visitor chose, or takes its own first one if the visitor chose none. The browsers of many phones do not show a PDF inside a page, so the link to open it is always there.
- `ExamplePage.tsx`: `DesignPicker` takes the place of the link to the PDF.
- A test in Python compares the designs, the palettes and the first palettes of `designs.ts` with `Template`, `Palette` and `FIRST_PALETTES`.

The page shows the PDF and not an image: for the 180 CVs, images of 100 ppi are 34 MB and SVG files are 60 MB, and the PDFs are 8 MB.

## New dependencies

None.

## Done when

- [x] Each of the 180 combinations has its file, and it is equal to what the current template gives
- [x] Choosing a design or a color changes the CV on the screen and the link to download it
- [x] The names of designs and palettes on the site are the ones of `Template` and `Palette`, checked by a test
- [x] It works with the keyboard and on the screen of a phone
- [x] The full check passes

## Not in this task

Generating a CV from the data of a visitor, which is M4.

## For the owner

At the end: try the designs on a computer and on a phone, and print one in black and white.

## Report (executor)

- `web/src/DesignPicker.tsx` has the two groups, the CV and its links. `web/src/designs.ts` has the names, and a test in Python compares them with the renderer.
- The 180 PDFs are 7.9 MB. The command that records an example writes its 30 too.
- Also changed: the test "asks for nothing" of `Home.test.tsx` allows radio buttons, because they ask for no data. Text fields and forms still fail. ADR 0026 says where the PDFs are now.
- Full check with the database: lint, formatting, types and the four commands of the site pass; 913 tests of Python passed and 23 were skipped, which need the real embedding model. The site has 251 tests.
- Tried in Chrome without a window: with the keyboard, the CV and both links change, the color stays when the design changes, only the chosen PDF is downloaded, and there are no errors. The size of a phone was tried with the PDF viewer off. Not tried: a real phone, Safari and Firefox.
- The local model wrote the code and the tests. The coordinator polished the swatches, the width of the cards and the viewer. Another session of the model reviewed it and found no defects.
