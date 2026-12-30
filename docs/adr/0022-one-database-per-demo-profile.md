# ADR 0022: Each demo profile has its own database

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-30
- **Decider:** JCesarC

## Context

The public demo offers up to five fictional profiles, and the visitor pastes a posting. The data
model holds one: `profile` is a single row, and facts, base CVs, headlines and summaries have no
owner. The maintainer's own installation has one person, and will keep having one.

## Decision

- **One PostgreSQL database for each demo profile**, all with the same schema and migrations, seeded
  from one profile file each. The request names the profile, and the server connects to its
  database. The names come from a fixed list, never from the request text.
- **The data model does not change.** The local installation stays one database.
- **A visitor only sends a posting.** The demo never stores a profile or a CV of a visitor.

## Options considered

| Option | Why not |
| --- | --- |
| An owner column on every table | Every query, check and unique constraint has to filter by it, and one that forgets mixes two people. It is a multi-user application, which the spec leaves out |
| One database seeded again for each request | Two visitors at once would see each other's profile |
| Only pregenerated examples | Costs nothing, but the visitor cannot try a posting of their own |

## Consequences

- One profile cannot read the facts of another, without any code that has to remember it.
- Migrations and the seed run once for each database.
- Limits and counters are global, so they need a place of their own outside the five databases.
- This does not prepare "try it with your own CV". Temporary data of visitors needs its own design,
  and may bring the owner column then.
