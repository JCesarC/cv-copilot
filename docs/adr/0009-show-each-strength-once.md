# ADR 0009: Show each strength once, and keep the details of each line

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC
- **Amends:** [ADR 0005](0005-draft-only-with-approved-words.md) and [ADR 0006](0006-projects-are-not-work-experience.md)

## Context

The first CVs for a real posting had no false claim, and were weaker than the base CV. The causes were in the code:

- **The five lines of a job repeated the same strength.** The points of a fact add up over requirements, so several facts about the same requirements won over the only good evidence of another one. Nothing told the maintainer what was left out.
- **Skills cut by how often they are used.** The posting asked for tests without naming a tool, so the testing tools, used in few facts, were the first to go.
- **The phrasing followed the template.** There is a single template, `backend`, so a full stack CV used the backend phrasing of each fact, even if the full stack one had the numbers and technologies that the posting wanted.
- **Evidence that nobody counted.** A must-have was supported only by a project, although a line of a job showed it too. The reason written by the model mentioned that job, and its list of facts did not. That list decides the points, so the line lost its place. The search could hide a fact in the same way: it offered at most 8 for each requirement, and more facts than that can share a common technology.
- **Drafts that lost their best part.** The model shortened an approved line by cutting its percentage. No rule noticed, because what was left was true.

A first version of this change let a job grow to eight lines if the page had room. The maintainer read the result and rejected it: there were already many lines, and what was missing was a better choice.

What the choice has to satisfy: the same coverage still gives the same CV, every choice can be explained, and the CV is short enough to be read.

## Decision

- **A job shows at most 5 lines, chosen one at a time.** Each time that a requirement was already shown, by any job, one more proof of it is worth half. A strong line can still repeat a requirement, but not five times while another one is missing. The points are the ones of ADR 0005.
- **What counts is what the line says.** In a requirement that names technologies, each one is shown apart: five lines about React do not show the MySQL that the same requirement asks for, so the first line that names it is worth all the points. A line that names none of them is worth half, because whoever reads the CV cannot see the proof. A requirement never gives a line more than its points, however many technologies it lists.
- **The lines prove the summary.** Each fact that the summary cites counts as one more nice-to-have. Without it, a summary can open with something that no line shows.
- **Two projects instead of three,** chosen in the same way after the jobs, so that they show what the jobs do not. One that names a technology of a must-have that no line names yet goes first, whatever its points. This rule is only for projects: in a job, a tool should not push out an achievement.
- **The only evidence of a must-have requirement always appears,** even over the limits. The report says that the requirement is supported, so the CV has to show it. A nice-to-have does not justify a longer CV.
- **A project does not stand in for a job.** If a job shows a must-have too, the CV has a line of that job, even over the limits.
- **Every fact that shows a requirement counts.** The coverage model names all of them, and the search offers, besides the first 8, every fact that used a technology that the requirement names.
- **The result lists what was left out,** so the maintainer does not have to discover it by comparing.
- **Languages go in one line of the header.** They are still lines with their facts and their checks. Only the place changes.
- **Skills add up use and relevance.** After the ones that the posting names, each technology gets a point for every fact that uses it, plus the points of the best requirement that one of those facts supports. The line holds 25 names instead of 15, and up to 40 if they do not make the CV a page longer. What the posting names is never cut. A relevant technology of a project can now go before an irrelevant one of a job.
- **The skills are cut at the end.** The checks read the longest list, and once every other line is final, code lays out the real CV and prints the names that fit. Fewer names cannot add a claim, so there is nothing to check again.
- **The phrasing is the one that names more of the technologies of the posting,** and then the one for the role. The template only decides how the CV looks.
- **A draft cannot lose a number or a technology (rule 8).** Code checks it, and the line is drafted again with the reason. As always, the last try is the approved text. The prompt also asks to keep the result of the work, and to cut only above 35 words instead of 25, because a line of 35 words takes the same two lines of the page.

## Options considered

| Option | Why not |
| --- | --- |
| More lines if the page has room | It was tried. It adds the repeated lines too, and a reader skims a long list |
| Show a requirement once and give no value to a second proof | A line that proves three important requirements would lose to one that proves a minor one |
| Give the points once for each technology | A line that lists six tools would win over any achievement, and a second one like it too |
| Give no points to a line that does not name the technology | "Reduced the latency of the API" is still proof for a requirement about backend services in Python |
| Always give a line to the facts of the summary | The summary is written for a role. One that cites five facts would choose the whole job, whatever the posting asks for |
| Let a model choose the lines that stand out | Two runs could give two CVs, and "the model preferred it" explains nothing |
| Offer more than 8 facts for every requirement | It adds noise to the ones that name no technology, and a fixed number fails again when the profile grows |
| Give points to every fact that has the technology, without asking the model | Having used a tool does not show "3 years in production", so it would skip the judgment that coverage exists for |
| No projects in a CV with years of experience | A project can be the only evidence of something that the posting asks for |
| Order the skills only by relevance | A tool of one relevant fact goes before a framework used in several |
| Put frameworks and databases before other skills | The technologies have no category. It is worth doing together with skills in groups |
| Ask for the details only in the prompt | It already asked to keep the numbers, and the model cut one |
| Keep only the technologies that the posting asks for | The line would lose what makes it credible, to save a word or two |

## Consequences

- The coverage does not say which of two facts is the better proof of a requirement, so both are worth the same. The order inside a job is still by points.
- The graph receives a function that counts pages, for the skills. It holds the contact details, which take room too, so they stay out of the state and of every prompt.
- When the page is full, the skills after the 25th are left out, even a common one that the posting does not ask for.
- The diff shows the languages as new if the base CV has them in a section of their own.
- A draft generated before this change has another layout, so `approve` asks to generate it again.
- Rule 8 leaves less to shorten: a long text full of numbers stays long. The place to fix that is the variant.
- What a line says without a number or a technology is only protected by the prompt.
- The limits (5 lines, 2 projects, 25 and 40 skills, 35 words) and the half come from one real posting and the judgment of the maintainer, not from a measurement.

## When to revisit

- The golden cases (M1) give data to tune the limits and the value of a repeated requirement.
- A CV of one page is wanted even when these limits need two. That is a different rule: it has to choose what to remove.
