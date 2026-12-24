# ADR 0010: Keep the approved text unless a shorter one saves a page

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC
- **Amends:** [ADR 0005](0005-draft-only-with-approved-words.md) and [ADR 0009](0009-show-each-strength-once.md)

## Context

A model adapted every experience and project line to the posting: it moved the relevant part to the front, or cut long sentences. For a real posting, the CV had room left and one line still came back worse than the approved one: the list of technologies had moved to the end, where it read as part of another thing. Both texts were true, so no check noticed.

The maintainer wrote and approved each text. A change is only worth the risk if it buys something.

## Decision

- **A line starts with its approved text.** If the CV fits in one page with the approved texts, the drafting model is not called at all: there is no page to save.
- **A model writes another text for two reasons only:** the CV takes more than a page, or the approved text failed a check.
- **The model is asked to shorten,** not to reorder. A different order takes the same room.
- **At the end, each rewritten line gets its approved text back if the CV does not get a page longer.** The lines are tried in the order of the CV. The page is measured with the fewest skills, so an approved text goes before a skill past the twenty-fifth.
- **The restored text is checked like a draft,** by the rules and the judge. A text that failed them is not tried again.
- **The result says why each rewrite that is left was needed:** the page, or what a check found in the approved text. The second one tells the maintainer what to fix in the profile.

## Options considered

| Option | Why not |
| --- | --- |
| Keep adapting every line | It changes approved words for no measurable gain, and the maintainer has to review each change |
| Draft every line and then restore, without the shortcut | The same CV, and a model call whose answer is thrown away whenever the CV fits in one page |
| Remove the drafting model | A CV one line over the page would have no way back, and a text that a check rejects would be lost |
| Restore without checking again | The approved text would be the only line that the judge never read with these facts |
| Choose the lines to restore so that as many as possible go back | Harder to explain, for a difference of one line in rare cases |

## Consequences

- Most CVs carry the approved texts, with one model call less.
- Nothing in a line moves towards what the posting asks for. The place for that is another variant of the fact, which the selection already picks when it names more of the technologies of the posting.
- The limit is the number of pages that the drafts give, not one page: a CV that needs two keeps every approved text that fits in them.
- The fictional CVs fit in one page, so the evals need a run with no room to call the drafting model.

## When to revisit

- The golden cases (M1) show approved texts that should be adapted even with room to spare.
- A CV of exactly one page is wanted. Then the lines to remove have to be chosen, and not only shortened.
