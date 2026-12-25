# ADR 0021: A proposed credential is a fact that waits for the maintainer

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-25
- **Decider:** JCesarC

## Context

`add_credential` lets a chat model add a course or certification to the fact base. The model can be
wrong, and it can read third-party text that carries instructions. Nothing that it writes may reach
a CV without the maintainer (spec, section 8). A CV line also needs an approved variant, so a
verified credential without one would still not appear.

## Decision

- **It is stored as an ordinary fact, unverified**, with source `mcp`. Search, generation and every
  check already ignore unverified facts.
- **Code writes its line** from the title and the organization. The model supplies data, not
  wording.
- **`copilot verify-fact` verifies the fact and approves that line with one question**, after showing
  both. There is no MCP tool for it.
- **Technology names that only unverified facts use are ignored by the checks.** The validator reads
  the whole vocabulary, so a made-up name would otherwise change which lines it rejects.
- **The ID comes from a key built like the ones of the profile file.** The command prints the entry
  to paste there, and importing it finds the same fact instead of a duplicate.
- **Only the maintainer can delete a proposal**, with `verify-fact --discard`. The tool cannot
  change or replace one, so what was reviewed is what gets verified.

## Options considered

| Option | Why not |
| --- | --- |
| A separate table for proposals | A migration and a second shape of the same data, to hide what `verified_at` already hides |
| `verify-fact`, then `approve-variant` | Two commands to review a title and an issuer |
| The model writes the line | It would be new wording to check, for a line that only names the credential |
| Write into the profile file from the server | It would edit the maintainer's hand-written file on the word of a model |
| Let the tool overwrite a proposal | It could change between the maintainer reading it and confirming it |

## Consequences

- Until the entry is pasted, the credential exists only in the database.
- A Spanish CV needs a Spanish variant, written in the profile file, unless the credential was
  proposed in Spanish.
- A course proposed as in progress is finished by editing its entry in the profile file.
