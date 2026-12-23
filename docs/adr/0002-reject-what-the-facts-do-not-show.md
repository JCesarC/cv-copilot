# ADR 0002: The validator rejects whatever it cannot find in the facts

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-23
- **Decider:** JCesarC

## Context

[Rules 2 to 4](../spec.md#7-validation-rules-non-negotiable) say that every number, technology, organization, title and date of a CV line must exist in the facts it cites. A line is free text written by a model, so the validator first has to decide which words are claims.

What the choice has to satisfy:

- **An invented name must not pass.** It is the worst failure of this product: it reaches a company with the maintainer's name on it.
- **The invented name is unknown by definition.** It is not in the fact base, so there is no list to look it up in.
- **Explainable and repeatable.** The same line always gets the same answer, with a reason that the drafting step can act on. It runs on every retry and in CI, so it should cost nothing.
- **English and Spanish.**

## Decision

- **Look for support, not for violations.** Every word that looks like a name (a capital letter inside a sentence, an acronym, a mixed-case word) must appear in the cited facts. The validator does not need to know what "Globex" is to reject it.
- **When in doubt, reject.** A number that cannot be read, an incomplete date or an unknown acronym is an error, not something to ignore.
- **Compare numbers with what they measure.** "40%", "40 ms", "$40" and "40 services" are different claims, so kind, value and unit have to match a metric.
- **Keep it in plain functions.** Regular expressions over the text and the facts, without a model or a database.
- **Leave meaning to the LLM judge (rule 5).** It runs afterwards, on lines whose names and numbers are already right.

## Options considered

| Option | Why not |
| --- | --- |
| Reject only known names that the fact does not have | Misses exactly the dangerous case, a name that nobody has recorded. It is still used for technologies, because it also catches them in lowercase |
| Named entity recognition model | One more model to download, in two languages, and its misses are silent: an employer it does not recognize would pass |
| Only the LLM judge | Not repeatable, costs money on every retry, and one model would be the only guard over another |
| Have the model declare its claims in a structured output | The model that invents a claim can also leave it out of the declaration |

## Consequences

- An unknown employer, technology or number is rejected without anybody listing it first.
- Correct lines are sometimes rejected. A generic acronym such as "REST" or a version such as "Python 3.12" fails unless the fact mentions it. The fix is to complete the fact, which also makes the fact base better.
- Drafting has to follow the same conventions: sentence case, "2,000" instead of "2000", and titles written whole.
- Some claims still pass and depend on the judge and on the maintainer's review: numbers written as words ("doubled", "five engineers"), a real number attached to the wrong thing, and an unknown one-word name that opens a sentence.

## When to revisit

- The sample set or the golden cases show many correct lines dropped after their retries.
- An unsupported claim of a kind that these rules should catch reaches the maintainer's review.
