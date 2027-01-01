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

- [x] For each JSON there is one `<details>` for each entry of `lines`, with the summary of every fact in its `fact_ids`
- [x] In `senior-backend--backend-engineer`, the experience is under 2 jobs: "Senior Backend Engineer" at Acme Robotics and "Backend Developer" at Example Logistics
- [x] A line with `text` "Short." and `approved_text` "Short and long." shows both. A line where they are equal shows its text once
- [x] The full check passes

## Not in this task

The rejected lines (T-11). Changing the JSON: if it lacks something, stop and report it.

## For the owner

Open three lines of each example with the keyboard only, and compare the facts with the profile.

## Report (executor)

- `web/src/CvLines.tsx` (new) shows every line of the CV under its section, and under its job or project. Each one opens to its facts. A shortened line also shows its approved text.
- `ExamplePage.test.tsx` counted every `<h3>` of the page. Now it looks only at the coverage, because the lines have headings too. It still checks every requirement.
- Full check with the database: lint, formatting, types and the four commands of the site pass; 809 tests passed and 23 were skipped, which need the real embedding model. The site tests also pass with the six examples of T-13.
- The local model wrote the code and the tests, in two short tasks. Another session of it reviewed them and found no defects. The coordinator looked at the page on a screen of a computer.
- Not checked: opening the lines with the keyboard. That is for the owner.
