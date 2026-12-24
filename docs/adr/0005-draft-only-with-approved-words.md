# ADR 0005: Drafts only use words that the maintainer approved

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-23
- **Decider:** JCesarC
- **Extended by:** [ADR 0006](0006-projects-are-not-work-experience.md), which adapts project lines too and adds their technologies to the skills line, and [ADR 0007](0007-summaries-are-written-by-the-maintainer.md), which adds a summary
- **Amended by:** [ADR 0009](0009-show-each-strength-once.md), which changes how the lines of a job are chosen and what a draft can cut, and by [ADR 0010](0010-keep-the-approved-text-when-it-fits.md), which changes when a model is asked for a draft

## Context

`copilot generate` adapts a CV to a posting. The spec says that drafting uses approved variants verbatim whenever possible, and that a rewrite "can only shorten or reorder". What was open is how to guarantee it, which steps need a model, and what happens to a line that fails.

What the choice has to satisfy:

- **Zero unsupported claims.** The deterministic rules catch wrong numbers and names ([ADR 0002](0002-reject-what-the-facts-do-not-show.md)). They do not see "led" where the fact says "contributed", which left the judge as the only guard over plain words.
- **Useful tailoring.** The reader of each posting should find what they asked for first.
- **Defensible.** The maintainer has to be able to explain why each line is in the CV.
- **Robust to the posting.** Its text is written by a third party and can contain instructions for a model.

## Decision

- **Every word of a line must be in the variants it cites,** except for a short list of articles, prepositions and "and". Code checks it as part of rule 7, before the judge. The list has no negations, quantities or verbs.
- **Code selects and orders the facts.** The model decides whether a fact supports a requirement (coverage). From there, points decide: 4 for a must that is covered, 2 for a must that is partial or a nice-to-have that is covered, 1 for a nice-to-have that is partial. A job keeps up to 5 relevant lines and at least 3 lines if it has them.
- **The model only rewrites experience.** Degrees, certificates and languages go as they were approved.
- **The skills line is written by code:** the technologies of verified work facts, the ones that the posting names first and spelled as in the posting. Technologies that come only from a course stay with the course.
- **There is no summary.** A summary combines facts into a new statement, so it cannot be a shorter variant of any of them.
- **The last try is the approved text.** A good fact is not lost because of two bad rewrites. A line is dropped only when its approved text, or three drafts, fail.
- **The judge reads every line, with its facts and without the posting.** A line without a clear verdict is rejected.
- **The graph has no database.** It receives facts and returns checked lines. Loading, rendering and storing happen around it, so the evals run the same graph without PostgreSQL.

## Options considered

| Option | Why not |
| --- | --- |
| Free rewriting, checked by the judge | One model would be the only guard over another, for the most common way to exaggerate |
| Always verbatim, without a drafting model | The safest, but a long line cannot be cut and nothing in it moves towards what the posting asks for |
| Compare meaning with embeddings | "Led" and "contributed to" are close in any embedding, and it needs a threshold |
| Let the model select the facts | Two runs could give two CVs, and "the model preferred it" explains nothing |
| One model call per line | Finer retries, but about 15 calls instead of one per round, and the judge would repeat its instructions each time |

## Consequences

- An instruction hidden in a posting cannot add a claim to the CV: its words are not in the approved text.
- Drafts cannot fix the style of a variant, use a synonym that the posting prefers or change a tense. The place for that is a new variant, which the maintainer approves once and reuses.
- Cutting and moving words can still change a meaning ("Contributed" can be cut). That is what is left to the judge, and to the maintainer's review.
- The points and the limits per job are a first guess without data behind them.
- LangGraph brings LangSmith, which sends the state of a run to its servers if `LANGSMITH_TRACING` is set. The pipeline turns it off explicitly, because the state holds the facts.

## When to revisit

- Real CVs show that the approved text is used almost always: then the drafting model is not worth its cost.
- The golden cases (M1) show the wrong facts selected, which is the data needed to tune the points.
- The maintainer wants a summary. It could be a text that the maintainer writes and approves, with the facts it rests on.
