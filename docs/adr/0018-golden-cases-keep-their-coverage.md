# ADR 0018: Golden cases keep their coverage

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC

## Context

The limits and points of the selection were set with a single real posting. Tuning them needs several postings and what the maintainer would have chosen for each. Running the whole pipeline for every value tried would cost money and mix two questions: whether the model read the facts well, and whether the code chose well among them.

## Decision

- A golden case stores the requirements of a posting **with the coverage that the model gave**, and the facts that the maintainer wants in the CV. Scoring runs `select_lines` only.
- Only work and project facts are scored. Education and languages always appear, and skills have their own rule.
- `golden-export` fills the expected facts with what the selection chose, so the maintainer corrects a list and does not write one.
- Real cases stay in `private/golden`. The public ones are rewritten over their own fictional profile, `evals/golden/profile.toml`, which is bigger than the sample so that the limits have something to leave out.

## Options considered

| Option | Why not |
| --- | --- |
| Ask the model in every run | Each value tried would cost money, and two runs could differ for reasons outside the selection |
| Add facts to `data/sample/profile.toml` | It would change what the paid evals and many tests measure |
| Label the coverage by hand too | The selection works on what the model answers, including the facts it leaves out |

## Consequences

- A case does not notice a change in the coverage prompt. The paid evals measure that.
- Editing or renaming a fact key can make a case fail until it is corrected.
- A case made from the maintainer's own CV leans towards agreeing with what was chosen. Cases are worth as much as the corrections made to them.
