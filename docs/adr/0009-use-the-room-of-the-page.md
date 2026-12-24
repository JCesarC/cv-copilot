# ADR 0009: Use the room of the page, and keep the details of each line

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC
- **Amends:** [ADR 0005](0005-draft-only-with-approved-words.md) and [ADR 0006](0006-projects-are-not-work-experience.md)

## Context

The first CVs for a real posting had no false claim, and were weaker than the base CV. The causes were in the code:

- **A fixed limit of 5 lines per job.** For somebody with one long job, it left out strong evidence while a third of the page was empty. A fourth project was left out in the same way. Nothing told the maintainer.
- **Skills cut by how often they are used.** The posting asked for tests without naming a tool, so the testing tools, used in few facts, were the first to go.
- **The phrasing followed the template.** There is a single template, `backend`, so a full stack CV used the backend phrasing of each fact, even if the full stack one had the numbers and technologies that the posting wanted.
- **Drafts that lost their best part.** The model shortened an approved line by cutting its percentage. No rule noticed, because what was left was true.

What the choice has to satisfy: the same coverage still gives the same CV, every choice can be explained, and a CV does not get longer without a reason.

## Decision

- **The limits depend on the room.** A job keeps 5 relevant lines and there are 3 projects, as before. Then a job can grow to 8 relevant lines and the projects to 5, one line at a time and the most relevant first, while the CV has the same number of pages. Code lays out the real CV to know it, which takes a few milliseconds.
- **The only evidence of a requirement always appears.** The report says that the requirement is supported, so the CV has to show it, even over the limits.
- **The result lists what was left out,** so the maintainer does not have to discover it by comparing.
- **Skills add up use and relevance.** After the ones that the posting names, each technology gets a point for every fact that uses it, plus the points of the best requirement that one of those facts supports. The line holds 25 names instead of 15, and up to 40 if the page has room. What the posting names is never cut. A relevant technology of a project can now go before an irrelevant one of a job.
- **The room goes first to work and projects that support a requirement,** then to more skills, and then to projects that do not.
- **The skills are cut at the end.** The checks read the longest list, and once every other line is final, code prints the names that fit. Fewer names cannot add a claim, so there is nothing to check again.
- **The phrasing is the one that names more of the technologies of the posting,** and then the one for the role. The template only decides how the CV looks.
- **A draft cannot lose a number or a technology (rule 8).** Code checks it, and the line is drafted again with the reason. As always, the last try is the approved text. The prompt also asks to keep the result of the work, and to cut only above 35 words instead of 25, because a line of 35 words takes the same two lines of the page.

## Options considered

| Option | Why not |
| --- | --- |
| A higher fixed limit | It fills the page of one long job, and adds a page to somebody with four |
| No limit, only the room | One job could be a wall of 15 lines, and nobody reads the last ones |
| Estimate the room by counting words | It is wrong near the end of the page, which is the only place where it matters |
| Lay out the CV after drafting, and remove what does not fit | More exact, but it pays for drafting and judging lines that nobody will see |
| Fill the room with work that the posting does not ask for | White space is better than noise |
| Ask for the details only in the prompt | It already asked to keep the numbers, and the model cut one |
| Order the skills only by relevance | A tool of one relevant fact goes before a framework used in several |
| Put frameworks and databases before other skills | The technologies have no category. It is worth doing together with skills in groups |
| Keep only the technologies that the posting asks for | The line would lose what makes it credible, to save a word or two |

## Consequences

- The graph receives a function that counts pages. It holds the contact details, which take room too, so they stay out of the state and of every prompt.
- The lines are chosen with the approved texts. If drafts are shorter, or a line is dropped, the room goes to more skills and not to more lines.
- A second page that is almost empty counts as room, so a CV that needs one can grow inside it.
- Rule 8 leaves less to shorten: a long text full of numbers stays long. The place to fix that is the variant.
- When the page is full, the skills after the 25th are left out, even a common one that the posting does not ask for.
- What a line says without a number or a technology ("evals in CI") is only protected by the prompt.
- The limits (5 and 8, 3 and 5, 25 and 40, 35 words) come from a few real CVs, not from a measurement.

## When to revisit

- The golden cases (M1) give data to tune the limits.
- A CV of one page is wanted even when the first limits need two. That is a different rule: it has to choose what to remove.
