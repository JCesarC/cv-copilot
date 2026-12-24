# ADR 0012: Run the evals by hand

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC

## Context

The evals call the real model. CI ran them on every push to a pull request that touched code, the
evals or the sample data. Several branches with several pushes each pay for that many runs, mostly
for changes that cannot change what the model is asked or how its answer is checked. The project
has one developer who pays for the API, and that cost would take the whole budget.

## Decision

- **CI never calls the model on its own.** The evals run when the maintainer starts the Evals
  workflow on a branch, or with `uv run python -m evals` on their machine.
- **Run them when a change can alter a decision of the pipeline:** prompts, models, selection,
  retrieval, validators, the judge, or the evals and sample data themselves. The maintainer and
  whoever makes the change agree on it, once the branch is ready and not on each push.
- **The `evals` check stays required and calls nothing.** On a pull request that touches those
  paths it shows a warning that the evals did not run.
- **The maintainer checks the result before merging.** A failed or missing run does not block.

## Options considered

| Option | Why not |
| --- | --- |
| Keep running them on every pull request | The cost grows with the number of pushes, not with the number of risky changes |
| Make the required check fail until the evals pass on the last commit | Every later push would ask for another paid run, and the maintainer chose to decide case by case |
| Remove `evals` from the required checks | It takes a change of the branch protection, and the warning on the pull request would be easy to miss |
| Run them on each merge to `main` or on a schedule | It pays for runs nobody asked for, and finds a regression after it is merged |

## Consequences

- A regression can reach `main` if the evals are not run when they should. The unit tests of the
  validators still run on every pull request, but they do not measure the model.
- A green `evals` check no longer says that the evals passed.
- The warning is a list of paths, so a change can need a run without showing it.

## When to revisit

- M2 asks CI to block eval regressions. Decide then how often to pay for that.
- A regression reaches `main` that a run would have caught.
