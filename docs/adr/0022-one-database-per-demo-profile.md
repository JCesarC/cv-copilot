# ADR 0022: Each demo profile has its own database

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-30
- **Decider:** JCesarC

## Context

The public demo offers up to five fictional profiles. From M4 a visitor signs in, picks one and
pastes a posting. The data model holds one person: `profile` is a single row, and facts, base CVs,
headlines and summaries have no owner. The maintainer's own installation has one person, and will
keep having one.

## Decision

- **One PostgreSQL database for each demo profile**, all with the same schema and migrations, seeded
  from one profile file each. The request names the profile, and the server connects to its
  database. The names come from a fixed list, never from the request text.
- **One more database for accounts** and the counters of the limits.
- **A posting has an owner.** `postings` gets one column, `account_id`, which is null in the local
  installation. Requirements, coverage and CVs hang from the posting, so they inherit it. The same
  text pasted by two accounts is two postings, because generating again replaces the coverage.
- **Hiding is soft, deleting an account is not.** `postings` and accounts get `deleted_at`, and every
  read leaves out what has one. Deleting an account, or asking for it, erases its rows (spec,
  section 10).
- **The demo never stores a profile or a CV of a visitor.**

## Options considered

| Option | Why not |
| --- | --- |
| An owner column on every table now | Every query, check and unique constraint has to filter by it, for a feature ("try it with your own CV") that is not designed |
| One database for each account | The free plan is not made for that, and every sign-up would run the migrations |
| One database seeded again for each request | Two visitors at once would see each other's profile |

## Consequences

- One profile cannot read the facts of another, without any code that has to remember it.
- Between accounts, code does have to remember it: every request that takes an ID checks its owner,
  and tests try to read another account's data.
- Migrations and the seed run once for each database.
- Deleting an account erases its postings in every profile database, then the account.
- Hidden rows are kept, so the databases grow until an account is deleted.
- "Try it with your own CV" reuses the accounts, and still needs its own data design: facts, base
  CVs, headlines and summaries would need an owner too.
