# ADR 0028: Five designs for the CV, with fixed palettes

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2027-01-01
- **Decider:** JCesarC

## Context

The only template, `backend`, is readable but plain, and the site is the first thing that a visitor sees. The owner compared seven designs, kept five and asked to choose the design and its colors on the site. The specification asks for one column, because an ATS can mix two.

## Decision

- **Five new templates:** `classic`, `banner` and `playful` have one column. `sidebar` and `editorial` have two. `backend` stays, and is still the default of the tool, so that nothing changes for the CVs that exist.
- **Two columns are allowed only in `sidebar` and `editorial`**, and the site says that they are visual designs and that the others are the ones for an ATS. Each column is read whole, and the name comes first.
- **Six palettes:** graphite, teal, cobalt, emerald, coral and lime. They are fixed: a free color can leave a text that nobody can read. Every text has a contrast of at least 4.5 to 1.
- **Each design has its first palette:** `classic` graphite, `banner` teal, `playful` cobalt, `sidebar` emerald, `editorial` coral. `backend` keeps its color and has no palettes.
- **Lato and Poppins go in the repository**, with their licenses (SIL OFL 1.1), for the two designs with two columns. System fonts stay off, so that a Mac and CI give the same bytes.
- **The site has the PDFs already made:** 6 examples, 5 designs and 6 palettes are 180 files, about 8 MB. A visitor downloads only the one on the screen.
- **No levels of a skill, such as bars:** no verified fact says them. No photos.

## Options considered

- **Make the PDF in the browser.** Typst exists for WebAssembly, but it adds a dependency of several MB to show files that can be made before.
- **Make it in a server.** The open demo has none ([ADR 0026](0026-the-open-demo-replays-recorded-runs.md)).
- **Only one column.** It is the safest for an ATS, but the owner wants the variety, and the warning leaves the choice to the person.

## Consequences

- A change in a template writes its PDFs again with one command, free and in seconds. A test fails if somebody forgets it.
- The color never moves a text, so the number of pages depends only on the design. The pipeline shortens lines from that number: every design has to keep the pages of the recorded examples.
- `copilot generate --template` accepts the new designs. The palette is always the first one of the design, because `cv_versions` does not store it.

## When to revisit

In M4, when a visitor generates a CV on the site: the palette needs a column in `cv_versions`.
