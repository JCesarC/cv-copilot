# T-09: Create the page of an example

Branch: `feat/m3-example-page`
Needs: T-07 and T-08 merged
Covers: M3, "picks an example and sees the coverage [...] and the PDF". Section 8, "the page says that it is a recorded run"

## Goal

A page for each recorded example, at `/examples/<id>`, with the posting, its coverage and the PDF.

## Read first

- `src/copilot/demo/example.py`: the shape of the JSON
- One file of `web/content/examples/`
- `web/src/App.tsx`, `web/src/App.test.tsx` and `web/src/pages/Home.tsx`

## Change

- `web/src/examples.ts`: the types of the JSON, `parseExample(value: unknown): Example`, which throws when `schema_version` is not 1, and `examples: Example[]`, sorted by ID, from `import.meta.glob("../content/examples/*.json", { eager: true })`.
- `web/src/pages/ExamplePage.tsx`, with `{ example }: { example: Example }`:
  1. The notice: "This is a recorded run. It was made once on <date>, with <models>, and it is shown as it came out." The person and the companies are fictional.
  2. The posting: its title, its company, and its text inside `<details>`, as text and never as HTML.
  3. The coverage: the number of covered, partial and gap, then each requirement with its status in words, not only in color, its rationale and the summaries of its facts.
  4. When there are more gaps than covered requirements: "This posting has little to do with this profile, so it shows many gaps."
  5. A link that downloads `/examples/<id>.pdf`.
- `web/src/App.tsx`: the path `/examples/<id>`, with or without a final `/`. An ID that does not exist is "Page not found".
- `web/vercel.json`: `/examples/:id` is answered with `/index.html`, so that a shared link opens.
- `web/src/pages/ExamplePage.test.tsx`: the cases below. They compare with the JSON, so that they still hold when T-13 adds files.

## New dependencies

None.

## Done when

- [x] `<App path="/examples/<id>" />` shows its example for each JSON, and `web/public/examples/<id>.pdf` exists
- [x] Each page shows all the requirements of its JSON in the same order, each with its status and rationale, and the three numbers of the coverage add up to how many there are
- [x] The notice has the date of `run.recorded_at` and every name of `run.models`
- [x] An example with 1 covered, 0 partial and 6 gaps shows the sentence of point 4. One with 4, 0 and 3 does not
- [x] A posting whose text has `<b>x</b>` gives `&lt;b&gt;x&lt;/b&gt;`
- [x] `parseExample({ schema_version: 2 })` throws, and the message contains "schema_version"
- [x] `<App path="/examples/nothing" />` contains "Page not found"
- [x] The full check passes

## Not in this task

The lines of the CV (T-10), the rejected ones (T-11) and the list of examples (T-12). The
replay of the run is T-14: here the page shows the finished result.

## For the owner

Open both examples on a computer and on a phone, and download the PDF.

## Report (executor)

- `/examples/<id>` shows a recorded example: the notice, the posting, the coverage and the PDF.
- One difference with the card: the link to the PDF is after the notice and not at the end, because the list of requirements is long on a phone. The title of the posting is the heading of the page, so it is before the notice.
- Full check with the database: lint, formatting, types and the four commands of the site pass; 809 tests passed and 23 were skipped, which need the real embedding model. The site has 9 tests.
- The coordinator looked at both examples, one on a screen of a computer and one of a phone.
- The local model wrote the code and the tests, in three short tasks. Another session of it reviewed them and found only the order of the link.
- Not checked: `web/vercel.json`, which only Vercel reads. T-15 publishes the site.
- For a later card: a requirement with many facts fills the screen of a phone.
