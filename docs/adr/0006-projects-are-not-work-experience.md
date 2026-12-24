# ADR 0006: Projects are a kind of fact, and not work experience

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC
- **Amended by:** [ADR 0009](0009-use-the-room-of-the-page.md), which changes the number of projects and the order of the skills

## Context

The fact base could hold jobs, studies and languages, but not something built outside a job. The only way to record a project was as an achievement, and then it was printed under Experience like a job, with its years counted as years of experience. Both say something false without any single line being false, so neither the validator nor the judge could catch it.

What the choice has to satisfy:

- **Honest.** Nobody who reads the CV should take a project for a job.
- **Useful.** A project is often the only evidence of a technology, so it has to count for something.
- **One pipeline.** Projects need the same evidence, approval, search and validation as any other fact.

## Decision

- **`project` is a new kind of fact,** with a title and a start date. The organization is optional. The start date is required because, as with work, a missing one would read as something current.
- **Projects are printed in their own section,** after Experience, with a title and dates like a job. The renderer refuses a project in Experience, and work in Projects.
- **A project never adds years of experience.** The coverage prompt says so, and code removes the dates of projects from it, so the model has nothing to add up. By itself, a project makes a requirement of professional experience partial at most.
- **The technologies of a project support the skills line.** The line says that the person has worked with each one, which is true. A technology that was also used in a job cites the job, and when the line has no room for all, the ones used in jobs stay.
- **Up to three projects, with up to three lines each,** the most relevant for the posting first. A job always appears, because leaving it out would open a hole in the history. A project leaves none.
- **Project lines are adapted like experience lines.** They are sentences with something to cut or to move, and the rules of [ADR 0005](0005-draft-only-with-approved-words.md) hold for them: only approved words, and the approved text as the last try.

## Options considered

| Option | Why not |
| --- | --- |
| Keep them as achievements, with "Personal project" as the organization | It still prints as a job and still adds years, and only the habit of the maintainer prevents it |
| A flag on work facts | Every step that reads work would have to remember the flag, and forgetting it once is an inflated CV |
| A separate `projects` table | It would duplicate metrics, evidence, variants, search and validation for the same kind of statement |
| Leave the rule about years to the prompt | It depends on the model reading a table of dates and ignoring some of them every time |
| Only list the technologies of a project next to it, as with courses | A course shows that somebody studied a tool. A project shows that they used it |

## Consequences

- The migration replaces the CHECK constraint on `facts.kind`. Going back to the previous schema fails while there are projects, instead of deleting them.
- The skills line does not say which technologies come only from a project. The maintainer sees the facts behind it, and an interviewer finds the project in its section, unless it was not among the three selected.
- Paid freelance work is work: it is recorded as an achievement, with the client or the maintainer's own business as the organization.
- The limits are a first guess without data behind them, like the ones for jobs.

## When to revisit

- The golden cases (M1) show that a relevant project was left out, or that three are too many.
- A posting asks for links to projects. The evidence of a fact already holds them, but the CV does not print it.
