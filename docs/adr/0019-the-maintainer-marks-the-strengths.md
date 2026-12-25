# ADR 0019: The maintainer marks the strengths

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-25
- **Decider:** JCesarC
- **Extends:** [ADR 0009](0009-show-each-strength-once.md)

## Context

The selection gives points for the requirements that a fact supports and for being cited by the summary. Nothing says that one achievement is stronger than another, so a strong one loses when other lines already show the same requirements.

## Decision

A work or project fact can have `highlight = true` in the profile file. In the selection it is one more claim worth 4 points, the value of a covered must-have, halved like any other claim once shown. It is not sent to any model, and changing it neither verifies the fact again nor ends an approval.

## Evidence

Measured on 2026-12-25 on six real postings (private golden cases, coverage from the economy mode), marking one fact: precision went from 0.735 to 0.759 and recall from 0.798 to 0.824. Two cases improved, one got worse and three did not change. With 2 points, the value of a nice-to-have, there was almost no change, and 8 gave the same as 4. The gain is about one line in six CVs, so it does not show that the value generalizes.

## Options considered

| Option | Why not |
| --- | --- |
| Deduce strength from the metrics of a fact | A number is not always the best achievement |
| Cite the fact in the summaries | It changes what the summary claims to rest on, one role at a time |
| Change the limits or the points of requirements | On the same cases, the best combination gained 0.006 in F1 |

## Consequences

- It weighs on every posting, also the ones where the fact matters little.
- Marking many facts cancels the effect.

## When to revisit

- More golden cases show that 4 is too much or too little.
