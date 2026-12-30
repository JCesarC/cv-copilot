# ADR 0025: Our own sign-in with Google and GitHub

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-30
- **Decider:** JCesarC

## Context

From M4 a visitor needs an account to generate a CV for their own posting. That limits the spend per
person, keeps each one's results apart, and is the base for trying it with one's own CV later. The
site is Next.js, the API is FastAPI and the database is Neon. The maintainer asked for a sign-in of
the project's own that never stores a password.

## Decision

- **The FastAPI application signs visitors in**, with Google and GitHub only.
- **The protocol comes from a maintained library,** [Authlib](https://github.com/authlib/authlib),
  not from code of our own.
- **Accounts and sessions live in the accounts database** (ADR 0022). No password and no token of
  Google or GitHub is stored.
- **Name and email stay out of every prompt**, like the contact details of a profile.

## What we take on

- **The authorization code flow with `state` and PKCE** for both providers
  ([GitHub supports it](https://github.blog/changelog/2025-07-14-pkce-support-for-oauth-and-github-app-authentication/)).
  Redirect addresses are fixed, never taken from the request.
- **Identity.** Google is OpenID Connect: the ID token is verified. GitHub is not: the user and the
  [verified email](https://docs.github.com/en/rest/users/emails) are read from its API.
- **Cookies.** A random session ID in a cookie that is `HttpOnly`, `Secure` and `SameSite=Lax`. The
  database keeps its hash, not the ID. The site and the API share one domain.
- **Expiry and revocation.** A session ends after 7 days, and signing out or deleting the account
  ends it on the server at once.
- **Forged requests.** Every request that changes something checks where it comes from.
- **Linking.** An account is identified by the provider and its ID for the person. Two providers join
  one account only when both report the same email as verified.
- **Tests** for each of these, including a callback with a wrong `state` and a revoked session.

## Options considered

| Option | Why not |
| --- | --- |
| Neon Auth (Managed Better Auth) | Less code and less risk, and [it can serve OAuth for the MCP server](https://neon.com/docs/auth/guides/plugins/oauth-provider) (beta). But the sign-in would depend on one provider, and there is less of it to show and explain |
| A one-time code sent by email | No password either, but it needs a mail provider, a domain and protection against sending to strangers or guessing the code. Planned for later (below) |
| A separate sign-in service, such as Clerk or Amazon Cognito | One more provider that holds the personal data |
| Passwords of our own | The most work and the most risk |

## Later: a code by email

Not decided and not part of M4. The planned path is a small email module inside the API, with the
provider (SendGrid or another) behind an interface, after Google and GitHub work. A separate
service or function would add a deployment and a secret to protect for one kind of message. It
needs a verified domain, codes that expire and work once, and limits on how many can be asked for
and tried.

## Consequences

- More security code to write, test and keep up to date than with a managed service.
- We need our own Google and GitHub OAuth applications.
- Somebody without a Google or GitHub account cannot try the live demo. The open demo needs none.
- OAuth for the MCP server would need an authorization server, which this sign-in is not. It stays
  optional, in M5.
