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

Details after T-17. What is decided:

- The files are `web/public/examples/<id>/<template>-<palette>.pdf`, 180 in total. `copilot.demo.render` and `copilot.demo.record` write them, and the six `<id>.pdf` go away.
- Two groups of options, design and color, that work with the keyboard. Each design says if it is for an ATS or visual.
- The page shows the CV that is chosen, and the download is that file. Without a choice: Ada in `banner`, Noor in `classic` and Sam in `playful`, each with its first palette.
- The test that compares the PDFs with their JSON covers the 180.

## New dependencies

None.

## Done when

- [ ] Each of the 180 combinations has its file, and it is equal to what the current template gives
- [ ] Choosing a design or a color changes the CV on the screen and the link to download it
- [ ] The names of designs and palettes on the site are the ones of `Template` and `Palette`, checked by a test
- [ ] It works with the keyboard and on the screen of a phone
- [ ] The full check passes

## Not in this task

Generating a CV from the data of a visitor, which is M4.

## For the owner

At the end: try the designs on a computer and on a phone, and print one in black and white.

## Report (executor)

_What changed, output summary of the check, doubts, anything left out._
