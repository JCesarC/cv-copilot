# ADR 0015: An economy mode that reviews with the small model

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-24
- **Decider:** JCesarC

## Context

[ADR 0011](0011-use-the-smallest-model-that-passes.md) left coverage and the judge on Claude Sonnet
5.6, because Claude Haiku 5.5 did not pass their evals. Those two steps are most of the cost of a CV.
The maintainer wants a cheaper way for many CVs and personal use, and to keep the better judge for
the applications that matter most.

## Decision

- **`COPILOT_MODELS` chooses who reviews:** `quality` (default) uses Claude Sonnet 5.6, `economy` uses
  Claude Haiku 5.5. Analysis and drafting use Haiku in both.
- **In economy mode Haiku thinks longer (high effort) and gets extra rules,** one for each way it
  failed: it mistook studies for work in an industry, and accepted shortened lines that changed a fact.
  The extra rules are appended to the shared prompt, so a change to it reaches both modes.
- **The same evals and thresholds apply to both modes.** Their second look at rewritten lines always
  uses Sonnet, so that a model is not the only check of its own work.

## Options considered

| Option | Why not |
| --- | --- |
| Haiku on every step, no switch | Its evidence is weaker, and there would be no better judge to go back to |
| A command option | Every caller of the pipeline would pass it along; a variable also reaches the MCP server |
| One setting per step | More combinations than the evals can measure |

## Consequences

- A run of the evals costs US$0.077 in economy mode and US$0.458 in quality mode (measured).
- Economy mode passed on its second run. Its rules were written after reading its failures on these
  same cases, so passing says less than it would for unseen ones. Code still rejects what the facts
  do not show, and the maintainer still approves the diff.
- A change to the judge or coverage prompt has to be measured in both modes.

## When to revisit

- The golden cases (M1) show a difference between the modes.
- Economy mode approves a line that the maintainer finds untrue.
