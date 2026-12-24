# ADR 0004: Requirements are excerpts of the posting, not summaries

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-23
- **Decider:** JCesarC

## Context

`copilot analyze` turns the text of a posting into requirements. Everything after it depends on them: retrieval searches facts for each one, coverage marks each one as covered, partial or gap, and the validator uses their technologies to recognize names in a draft.

What the choice has to satisfy:

- **An invented requirement must not pass.** It would distort the coverage report and push the CV towards something that the company never asked for.
- **Checkable by code.** The server does not trust the model, here as in the rest of the pipeline.
- **English and Spanish.**
- **Measurable.** The evals have to tell a right requirement from a wrong one without another model as the judge.

## Decision

- **The model copies, it does not write.** The company, the title, the seniority, the location and each requirement are excerpts of the posting, in its language.
- **Code checks every value against the posting.** It ignores case, spaces, typographic quotes and Markdown emphasis, and compares whole words. A technology must be in the text of its own requirement.
- **What fails the check is discarded and shown,** instead of failing the whole analysis: one bad value should not cost the other ten.
- **A list item is one requirement,** even if it names several things. Coverage already has "partial" for the fact base that has only some of them, and splitting would lose the difference between "AWS and Terraform" and "SQS or RabbitMQ".
- **Claude Opus 5.6 at medium effort, with structured outputs** (the model was replaced by [ADR 0011](0011-use-the-smallest-model-that-passes.md)). The schema guarantees the shape of the answer. The check above covers its content.

## Options considered

| Option | Why not |
| --- | --- |
| Normalized summaries ("Python, 5+ years") | Easier to read, but code cannot tell a good summary from an invented one |
| Translate every requirement to English | The embedding model already matches a Spanish requirement to an English fact ([ADR 0001](0001-local-embeddings.md)), and a translation cannot be checked |
| A summary plus the quote that supports it | The quote can be real and the summary wrong. It moves the problem instead of solving it |
| Rules or regular expressions without a model | Postings have no common format, and many ask for things in prose |
| A smaller model | A posting costs a few cents at most, and a missed requirement is not noticed later. The evals can show whether a smaller one is enough |

## Consequences

- No analysis contains anything that the posting does not say. It can still miss a requirement, or mark an optional one as required: the evals measure that.
- Requirements read as the company wrote them, sometimes long or with little context ("Kafka.").
- Technologies keep the spelling of the posting. Whoever compares them has to resolve aliases, as rule 3 does.
- Security postings can trigger the safety classifiers of the model. The command then fails with "refusal" and stores nothing.

## When to revisit

- The evals or the golden cases show requirements discarded because the model rephrases them.
- Coverage is marked as partial so often, because of compound items, that the report stops being useful.
