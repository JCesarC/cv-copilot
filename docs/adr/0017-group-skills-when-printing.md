# 17. Group the skills when printing, not in the line

Date: 2026-12-24

## Status

Accepted

## Context

The skills section was one line of 25 to 40 names, which a reader has to go through to find one.
It should show them in groups: Languages, Backend, Frontend, Databases, Cloud & DevOps and AI.

The line is written by code, checked by rule 3, stored in `cv_lines`, compared in the approval diff
and cut to fit the page.

## Decision

- The line stays one list of names. The renderer splits it into groups, so the selection, the rules,
  the judge and the stored lines do not change.
- Code holds the usual group of common technologies. `technologies.category` stores only what the
  maintainer chose in the profile file, and wins over the usual group.
- A name without a group is printed under Other and reported. Dropping it would hide a skill, and
  guessing would put it somewhere without anyone noticing.

## Consequences

- The profile file works without changes. The maintainer corrects single technologies.
- The usual groups can improve without a migration or a new import.
- Groups take more rows than one line. The page is measured with them, so on a full page fewer of the
  extra names fit, or a line is shortened sooner.
- The groups are not stored with the CV. A group that changes before approval makes `approve` ask for
  a new CV, because the Markdown no longer matches.
