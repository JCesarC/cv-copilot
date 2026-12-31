# T-10: Show the facts behind each line

Branch: `feat/m3-facts-behind-lines`
Needs: T-09 merged
Covers: M3, "the CV with the facts behind each line"

## Goal

The visitor reads the CV, and opens any line to see the facts behind it.

## Read first

- `web/src/pages/ExamplePage.tsx`, its test and `web/src/examples.ts`
- `src/copilot/domain.py`: `Section`

## Change

- `web/src/CvLines.tsx`, with `{ example }: { example: Example }`: the lines grouped by section, in the order of the JSON, which is the one of the PDF. Do not sort them. In experience and projects, also by the title, organization and period of the first fact. Each line is a `<details>`: its text, and inside it the summary, organization and period of each fact. When `text` and `approved_text` differ, it also shows the approved text and says that a model shortened it.
- `web/src/pages/ExamplePage.tsx`: it shows the lines after the coverage.
- `web/src/CvLines.test.tsx`: the cases below.

## New dependencies

None. `<details>` opens with the keyboard by itself.

## Done when

- [ ] For each JSON there is one `<details>` for each entry of `lines`, with the summary of every fact in its `fact_ids`
- [ ] In `senior-backend--backend-engineer`, the experience is under 2 jobs: "Senior Backend Engineer" at Acme Robotics and "Backend Developer" at Example Logistics
- [ ] A line with `text` "Short." and `approved_text` "Short and long." shows both. A line where they are equal shows its text once
- [ ] The full check passes

## Not in this task

The rejected lines (T-11). Changing the JSON: if it lacks something, stop and report it.

## For the owner

Open three lines of each example with the keyboard only, and compare the facts with the profile.

## Report (executor)

_What changed, output summary of the check, doubts, anything left out._
