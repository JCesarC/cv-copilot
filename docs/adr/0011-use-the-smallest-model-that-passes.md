# ADR 0011: Use the cheapest model that passes the evals

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC

## Context

The four steps that call a model (analysis, coverage, drafting and the judge) used Claude Opus 5.6.
The maintainer pays for every call: each CV and each pull request that changes the code, because CI
runs the evals on it. Per million input and output tokens, [Opus 5.6 costs US$4 and US$20, Sonnet
5.6 US$2 and US$10, and Haiku 5.5 US$0.10 and US$0.50](https://platform.claude.com/docs/en/about-claude/pricing).

## Decision

- **Posting analysis and drafting use Claude Haiku 5.5, at medium effort.**
- **Coverage and the judge use Claude Sonnet 5.6,** because Haiku 5.5 did not pass their evals.
  Coverage gave a requirement more support than the facts do, and its accuracy over the sample CVs
  fell to 0.85. The judge accepted two shortened lines that changed what the fact says.
- **A step moves to Claude Sonnet 5.6 only if it does not pass the evals.** The thresholds of the
  evals do not change to let a model pass.
- **The evals report the tokens and the cost of each run,** so the next choice is made with numbers.

## Options considered

| Option | Why not |
| --- | --- |
| Keep Opus 5.6 | 40 times the price of Haiku 5.5 per token, without a measurement that says it is needed |
| Sonnet 5.6 everywhere | Half the price of Opus, still 20 times that of Haiku |
| Haiku 5.5 everywhere | The cheapest, but coverage and the judge did not pass the evals |

## Consequences

- A CV and a run of the evals cost a fraction of what they did. Coverage and the judge are most of what is left.
- A smaller model can miss more: a requirement in a posting, a fact that shows one, or a change of
  meaning. Code still rejects what the facts do not show, and the maintainer still approves the diff.
- The labeled cases are few, so passing them does not prove that the models are equal.
- Haiku 5.5 has no server-side fallback for a refusal. The command fails and says so, as before.

The numbers behind this decision, and what has been spent since, are in
[Model cost and quality](../costs.md).

## When to revisit

- The golden cases (M1) show a step that is worse than it was.
- A newer small model is released.
