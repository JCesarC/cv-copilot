# ADR 0007: The maintainer writes one summary per role, and no model changes it

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC
- **Extends:** [ADR 0005](0005-draft-only-with-approved-words.md), which left the summary out

## Context

The generated CV opened with the list of skills. A summary was left out because it combines several facts into a new statement, and so it cannot be a shorter variant of any of them. ADR 0005 named the way out: a text that the maintainer writes and approves, with the facts it rests on.

What the choice has to satisfy:

- **As safe as any other line.** It is the first thing a company reads, and the easiest place to exaggerate.
- **Right for the posting.** A cloud position and an AI position need different openings.
- **Predictable.** The maintainer knows how the CV opens before generating it.

## Decision

- **One summary for each role and language,** in the profile file, with the keys of the facts that support it. The roles are `software` (the general one), `backend`, `cloud`, `ai` and `full_stack`.
- **The maintainer approves it with `copilot approve-summary`,** after rules 1 to 4 pass on all its facts together.
- **`generate` prints it word for word.** Rule 7 has an exception: a summary cites no variant, and its text and its facts have to be the approved ones.
- **The validator and the judge read it again in every CV,** and it has a single try. Its text cannot change, so a second try would only give the judge another chance to say yes.
- **Editing the text, its list of facts or any of those facts ends the approval,** even if the import file does not have the summary.
- **The words of the title choose the role,** in a fixed order: full stack, backend, AI, cloud and then software. `--role` overrides it, and the result always shows the role.
- **Without an approved summary the CV has none,** and the result says why. It is never replaced with the summary of another role.
- **A summary can open with a position in lower case,** such as "Ingeniera de software", which is a description and not a title. "Software engineer" already passed. A level ("Senior") still has to be in a title of its facts.

## Options considered

| Option | Why not |
| --- | --- |
| A model writes the summary for each posting | The most tailored, and a new statement that nobody approved, in the most visible line |
| A model shortens or reorders the approved summary | It is already short and written for the role, so there is little to gain and a meaning to lose |
| A new kind of variant, tied to several facts | A variant belongs to one fact, and import, search and selection rely on that |
| A model chooses the role | The title nearly always says it. Words cost nothing, and anybody can see why they matched |
| One role template per summary | The template is the layout. Four copies of the same layout would have to be kept equal |
| A general summary when the one of the role is missing | The maintainer would not notice that the right one is missing |

## Consequences

- The summary adapts to the role, and not to the posting. What the posting asks for appears right after it, in the skills and in the first lines of each job.
- A number of years ("7 years of experience") is rejected unless a metric has it. "Since 2019" passes if a cited job started that year, and it does not get old.
- A posting whose title names two roles gets the first in the order above. A wrong choice gives a less fitting opening, and never a false one.
- The role does not change the phrasing of the other lines, which still depends on `--template`.

## When to revisit

- The titles of real postings often choose the wrong role.
- The judge rejects summaries that the maintainer approved.
