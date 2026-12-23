# ADR 0003: Hybrid search inside PostgreSQL, merged with RRF

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-23
- **Decider:** JCesarC

## Context

For each requirement of a posting, the pipeline needs the few facts that may support it. The spec asks for full-text search and vector similarity. What was open is how to combine them, and what the result means.

Each search fails in a different way. Words miss paraphrases and anything written in another language. Vectors always return something, and cannot tell whether an exact name such as "pgvector" is there.

## Decision

- **Merge by position with RRF, `k = 60`.** A fact gets `1 / (60 + position)` from each list it is in. A text rank and a cosine distance are on different scales, and positions avoid having to calibrate one against the other. 60 is the usual constant and has not been tuned: there is no data yet to tune it with.
- **Match any word, not all of them.** PostgreSQL joins the words of a query with "and" by default. A requirement is a whole sentence, so almost no fact would match.
- **Add technologies at query time.** `facts.tsv` is a generated column and cannot read another table. Without this, a requirement for "AWS" would not match a fact whose technology is "Amazon Web Services".
- **Use each fact's language to read the query.** A posting does not say its language, and this way a fact is always compared with words stemmed like its own.
- **Ignore bare numbers in the query.** The 5 in "5 years of experience" would match "5 shipping carriers".
- **Let only approved variants count.** An unapproved text has no effect on a CV, not even on which facts are found.
- **Scan every verified fact.** With a few hundred rows there is no need for an index or for cutting each list before the merge.

## Options considered

| Option | Why not |
| --- | --- |
| Weighted sum of both scores | Needs normalization and weights, and there is no labeled data to choose them |
| Vectors only | As good on the sample below, but it cannot show that an exact name matched |
| Reranking with a cross-encoder | A second model to download and run, with no measured problem to solve |
| Elasticsearch or a separate vector database | Another service to run and keep in sync for a few hundred rows |

## Measurement

23 requirements over the 12 facts of the fictional profile: 16 taken from the sample postings and 7 in Spanish. The facts are recorded in English. r@1 is the share of requirements with a right fact in first place; r@3, in the first three.

| Search | r@1 | r@3 |
| --- | --- | --- |
| **Hybrid** | 21/23 | 23/23 |
| Vectors only | 21/23 | 23/23 |
| Words only | 17/23 | 19/23 |

Words fail on 4 of the 7 Spanish requirements, the ones that share no technology name with the fact.

This is a smoke test: with 12 facts, the first three are a quarter of the profile, and the same author labeled the answers. It shows that merging does no harm here. It does not show that it is better than vectors alone.

The similarity does not separate supported requirements from gaps. The right fact for a supported requirement was as low as 0.40, and the nearest fact for a gap ("Fine-tuning of open models") was as high as 0.54.

## Consequences

- Coverage cannot be decided with a threshold on the score or the similarity. The coverage step has to read the facts, and retrieval should give it several.
- Each result says whether it matched by words and how similar it is, so a surprising result can be explained.
- Names that lose their symbols when PostgreSQL splits words, such as C++ and C#, match each other. The vectors and the coverage step have to tell them apart.

## When to revisit

- The golden cases (M1) allow comparing hybrid with vectors only, and tuning `k`, on real data.
- The right facts stop appearing in the first results as the fact base grows. A reranker is the first thing to try.
