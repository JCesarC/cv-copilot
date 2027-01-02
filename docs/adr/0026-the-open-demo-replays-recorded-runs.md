# ADR 0026: The open demo replays recorded runs, saved as files of the site

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-31
- **Decider:** JCesarC

## Context

M3 shows finished examples with no server, no database and no model call. Each one is the output of
a real run, saved as it came out (spec, section 8), and it has to show the rejected lines and why.

Two things in the code decide how to do it:

- The database does not keep everything. `cv_lines.rejection` holds the last rejection of a line that
  was **dropped**. The drafts that were rejected before a line was accepted are only in memory, in
  `LineProgress.failures`. So is the reason why an approved text could not come back to a line that
  was shortened, in `LineProgress.refused`.
- A CV that fits in one page with its approved texts is never drafted. With a fake model that supports
  every requirement, the fictional profile fits in one page for the five sample postings, with no
  draft and nothing rejected. A profile that needs more than a page is what makes the model draft.

## Decision

- **An example is recorded while it is made.** `python -m copilot.demo.record` runs the normal
  pipeline on the seeded database of one demo profile, and writes the result that is in memory.
- **Two files for each example, in Git:** `web/content/examples/<id>.json` and
  `web/public/examples/<id>.pdf`
  (since [ADR 0028](0028-five-designs-and-fixed-palettes.md), a folder `<id>/` with one PDF for each design and palette). The ID is `<profile>--<posting file without extension>`. The JSON
  has a `schema_version`.
- **The JSON is part of the build of the site** ([ADR 0027](0027-the-site-is-react-built-with-vite.md)), so
  the browser asks nothing to a server.
- **The page replays the run and then shows its result.** The steps come from the JSON, so the replay
  invents none. It lasts 20 seconds whatever the example, says how long the real run took, and can be
  skipped. It goes line by line, and the page says so: the real run works on all the lines together.
- **Rejected lines are every rejected draft, every approved text that could not come back and every
  dropped line**, each with its rule and reason.
  An example without any says that the checks rejected nothing.
- **A run is not repeated to get a nicer result.** The command refuses to replace an example. One is
  recorded again only when its profile, its posting or the pipeline changed, and the pull request
  says why.
- **Unsupported claims stop an example twice.** Recording runs rules 1 to 4 and 7 again on the final
  lines, and the judge again on each rewritten one, as the evals do. CI repeats the rules on the
  saved files, without a model.
- **Contact details and evidence are not in the JSON.** The PDF has the contact details of the
  fictional profile.

## Options considered

| Option | Why not |
| --- | --- |
| Export a stored CV from the database | It lost the rejected drafts. Keeping them needs a new column and a migration, only for the demo |
| Use the in-memory run of the evals | It skips the analysis and the search, so it is not a real run |
| A server that reads a database | M3 needs neither, and it would cost work and quota |

## Consequences

- No change in the data model.
- Changing a fact or a text of a demo profile makes its examples stale: the check in CI fails until
  they are recorded again, which costs about US$0.05 each (estimate from `docs/costs.md`).
- M4 keeps these pages and adds its own.
- The examples travel together in the script of the site. With six of them that is small. If there
  are many more, each page loads its own.

## When to revisit

- The two runs of card T-07 have no rejected line. The criterion of M3 asks for them, so the owner
  decides what to show before the rest is recorded.
