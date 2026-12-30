# ADR 0025: Visitors sign in with Google or GitHub through Neon Auth

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-30
- **Decider:** JCesarC

## Context

From M4 a visitor needs an account to generate a CV for their own posting. That limits the spend per
person, keeps each one's results apart, and is the base for trying it with one's own CV later. The
site is Next.js, the API is FastAPI and the database is Neon.

## Decision

- **[Neon Auth](https://neon.com/docs/auth/overview)** (Managed Better Auth), in the accounts
  database. The users and sessions are stored in our own PostgreSQL, in the `neon_auth` schema.
- **Only Google and GitHub.** No passwords to store, reset or leak.
- **The API verifies the token itself**, with the
  [public keys of the service](https://neon.com/docs/auth/guides/plugins/jwt), and checks the issuer
  and the audience.
- **Name and email stay out of every prompt**, like the contact details of a profile.

## Options considered

| Option | Why not |
| --- | --- |
| A separate sign-in service, such as Clerk | One more provider that holds the personal data |
| Amazon Cognito | Ties the public demo to AWS, which is only applied as evidence (ADR 0023) |
| Passwords of our own | The most work and the most risk, for a demo |

## Consequences

- No new provider: it is part of the database already chosen, and
  [free up to 60,000 monthly users](https://neon.com/faqs/free-auth-service-60000-monthly-active-users).
- Production needs our own Google and GitHub OAuth applications; the shared Google one is only for
  development.
- Leaving Neon means moving the sign-in too. The users are rows in our database, so they can be taken
  along.
- The same service [can be the OAuth server of an MCP server](https://neon.com/docs/auth/guides/plugins/oauth-provider),
  in beta and with login and consent pages of our own. That is not part of M4.
