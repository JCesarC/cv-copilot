# T-14: Replay the run of an example

Branch: `feat/m3-replay`
Needs: T-11 merged
Covers: section 8, "saved as it came out and replayed as a simulation"

## Goal

The visitor watches how the posting became a CV, step by step, and then sees the result.

## Read first

- `docs/adr/0026-the-open-demo-replays-recorded-runs.md`
- `web/src/pages/ExamplePage.tsx`, its test, `web/src/App.tsx` and `web/src/main.tsx`
- `web/src/examples.ts` and `web/src/RejectedLines.tsx`

## Change

- `web/src/steps.ts`. Not `simulation.ts`: macOS does not tell it from `Simulation.tsx`.

  ```ts
  type Step =
    | { kind: "posting"; title: string | null }
    | { kind: "requirement"; text: string }
    | { kind: "coverage"; text: string; status: CoverageStatus; facts: number }
    | { kind: "rejected"; text: string; rejections: Rejection[] }
    | { kind: "accepted"; text: string }
    | { kind: "dropped"; text: string }
    | { kind: "done"; lines: number; dropped: number };
  export function stepsOf(example: Example): Step[];
  ```

  The order is: the posting, every requirement, every coverage, each line of `lines` (its rejected texts and then the accepted one), each line of `dropped` (its rejected texts and then `dropped`), and `done`.
- `web/src/Simulation.tsx`, with `{ example, replay, children }`:
  1. It says: "Replay of a recorded run. The real one took <seconds> seconds and worked on all the lines together. Here they go one by one."
  2. It shows the first step, and one more every `20_000 / steps` milliseconds, with `setTimeout` in an effect that clears it.
  3. The steps are under four headings: "Read the posting", "Look for facts", "Write and check each line" and "Result". A rejected text shows its rule with the words of T-11.
  4. While it runs, a button "Skip to the result". At the end, "Play again".
  5. `children` is the result, in `<section hidden={!finished}>`: it is always in the HTML, so the tests of the other cards do not change.
  6. The heading of the current part is in an `aria-live="polite"` element. The steps are not, because a screen reader would read all of them.
- `web/src/pages/ExamplePage.tsx`: the notice stays at the top, and the posting, the coverage, the lines, the rejected ones and the PDF go inside `Simulation`.
- `web/src/App.tsx` receives `replay` and passes it on, `true` by default. `web/src/main.tsx` passes `false` when `matchMedia("(prefers-reduced-motion: reduce)")` matches: the page then opens on the result, with "Play again".
- `web/src/Simulation.test.tsx`: the cases below.

## New dependencies

None. No library of animation.

## Done when

- [x] An example with 2 requirements, one line with 1 rejected text, one line without any and one dropped line with 3 gives 13 steps: `posting`, `requirement` twice, `coverage` twice, `rejected`, `accepted`, `accepted`, `rejected` three times, `dropped`, `done`
- [x] For each JSON, the number of steps is 2 + 2 × requirements + `lines` + `dropped` + every entry of `rejected`
- [x] With `replay`, the first HTML has 1 step, "Skip to the result", and the result inside `<section hidden="">`
- [x] With `replay={false}`, it has every step, "Play again", and the result in a `<section>` that is not hidden
- [x] It shows the `seconds` of the JSON
- [x] The tests of T-09, T-10 and T-11 pass with their expected values unchanged
- [x] The full check passes

## Not in this task

Calling a model or a server, real times for each step, and any step that is not in the JSON.

## For the owner

Watch one example from start to end, skip another, and play one again. Say if 20 seconds is too long.

## Report (executor)

- `web/src/steps.ts` turns a run into steps, and `web/src/Simulation.tsx` shows them one by one and then the result. The words of the rules moved to `web/src/rules.ts`, because two components use them.
- Two changes to the card: the steps are in a `<details>` that closes at the end, so that the result is not under all of them; and the last step is also next to the button, because on a phone the list grows under the screen.
- Full check with the database: lint, formatting, types and the four commands of the site pass; 877 tests of Python passed and 23 were skipped, which need the real embedding model. The site has 64 tests.
- Tried in Chrome without a window, with `senior-backend--ai-engineer`: 35 steps in about 20 seconds; skip and play again with the keyboard; with reduced motion it opens on the result; no errors, and nothing wider than the screen of a phone.
- No test covers the timer: the tests of the site have no browser.
- **Not from this card:** in the first run, 10 tests of `tests/integration/test_approve.py` failed, and the next run passed. This card changes no Python. The failures say that the facts "were edited after that": `approval.py` compares `approved_at`, from the clock of the computer, with `created_at`, from the clock of the database, and the tests do both things almost at once. It needs its own card.
- The local model wrote the steps, the component and their tests. The coordinator added the last step next to the button. Another session of the model reviewed it and found no defects.
