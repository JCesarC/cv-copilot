# ADR 0013: A headline names the work, and the maintainer writes one per role

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC
- **Extends:** [ADR 0007](0007-summaries-are-written-by-the-maintainer.md)
- **Changes:** rule 4 of the specification, for headlines only

## Context

Nothing under the name said what the maintainer is, or which position the CV is for. A headline does that, and it is the easiest line to inflate: one word turns a developer into a senior engineer or an architect.

Rule 4 rejects any title that no cited fact has. A headline is not a claim to have held a job with that name, so the rule as it was would refuse "Backend Engineer" to somebody whose jobs were called "Developer".

## Decision

- **One headline for each role and language,** written by the maintainer in the profile file with the keys of the facts that support it, and approved with `copilot approve-headline`.
- **It works like the summary:** same role, printed word for word, checked by the validator and the judge in every CV, a single try, and no fallback to another role. Editing it or one of its facts ends the approval.
- **Rule 4 has an exception for it.** A closed list of words for a field and a kind of work needs no fact. Every other word has to be in the cited facts, and a level or any other position only as part of an exact title of one of them. Numbers, technologies and dates are checked as in any line.
- **It needs at least one fact,** so rule 1 has no exception: every printed line can be traced.
- **Headlines and summaries share a table** (`role_texts`, with a `section`), because approval and its withdrawal are the same for both, and two copies of that logic could drift apart. Migration 0004 keeps the approved summaries.

## Options considered

| Option | Why not |
| --- | --- |
| The title of the posting | It is the company's name for the position, often with a level or a product that the facts do not show |
| A model writes it for each posting | A new claim that nobody approved, in the second line of the CV |
| The title of the latest job | It is already printed in the experience, and it is not always what the maintainer does now |
| Allow any position word that no level precedes | "Manager", "Architect" or "Founder" are claims too |
| No judge for headlines, because they are so short | The word list cannot tell that no fact shows mobile or AI work |
| A headline without facts | It would be the only line that cannot be traced |

## Consequences

- The closed list is short on purpose. A field that is missing from it ("Security Engineer") is rejected unless a cited fact has the word, and adding it is a change to the code.
- The list allows a field that the facts do not show ("Mobile Developer"). The maintainer and the judge have to catch that, and the evals label such a case.
- The judge prompt has a new paragraph, so the evals have to run before this is merged.

## When to revisit

- Real headlines are often rejected for a word that should be in the list.
- The judge rejects headlines that the maintainer approved.
