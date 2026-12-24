# ADR 0008: Compare the CV by content, and check it again before approving it

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC

## Context

Rule 6 says that a CV is approved after the maintainer reviews its diff against the base CV. Two things make that harder than it sounds:

- **A tailored CV reorders its lines on purpose.** A textual diff shows a line that moved as one deleted and one added, so nearly everything looks different and the real changes are lost among the others.
- **Time passes between generating a CV and approving it.** The maintainer may correct a fact in between, and the draft would still say the old thing.

The review only protects anybody if it is short enough to be read, and if what is read is what gets sent.

## Decision

- **Pair each line with the most similar one of the base CV, wherever it is.** Similarity is the share of common words, and below one half a line is new. Every line of the CV is shown as equal, changed or new, and then what only the base CV has.
- **A line under another job is a change,** even with the same words, because it credits the work to another employer.
- **Case, a final period and the way to write a range of dates are not changes.** Anything else is, including a single digit.
- **`approve` runs the deterministic rules again** on every line with the current facts, and renders the Markdown again to compare it with the stored one. That also covers the titles, dates and contact details, which are printed around the lines. If anything differs, the CV has to be generated again.
- **A text approved after the CV was generated also stops the approval.** It means that the text or its fact was edited, so the judge read something else.
- **The PDF is rendered again,** and replaced if the file is not identical. The same lines always give the same bytes.
- **The base CV is the active one on the day of the approval,** and the version stores which one it was.
- **An application turns its CV into sent,** and a sent CV cannot be used again. Another application needs its own version.

## Options considered

| Option | Why not |
| --- | --- |
| `difflib` or `git diff` on the Markdown | Simple, and unreadable as soon as the order changes |
| Ask a model to explain the differences | It could miss one, and this is the last check before a company reads the CV |
| Approve the draft as it was generated | It could say something that the maintainer has already corrected |
| Run the judge again when approving | It costs a call and a wait, and nothing it read has changed: an edit ends the approval of the text |
| Approve line by line | Too slow for the goal of ten minutes for each CV. A bad line is fixed in the profile, where the next CV gains too |

## Consequences

- The maintainer reads the whole CV once, with the old text next to each change.
- Pairing by words can match two lines that only sound alike, or miss a full rewrite. Both texts are always shown, so the mistake is visible and hides nothing.
- Correcting a contact detail or a template invalidates the pending drafts. Generating them again costs one run.
- Nothing updates the status of an application after it is logged. That belongs to the M1 tools or the M3 dashboard.

## When to revisit

- Real base CVs use a layout that the reader does not understand, and equal lines show as new.
- The maintainer sends the same CV to the same company through two channels.
