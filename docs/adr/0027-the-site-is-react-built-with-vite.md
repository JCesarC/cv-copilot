# ADR 0027: The site is a React application built with Vite

- **Status:** Accepted when the pull request that adds it is merged. It replaces the Next.js that
  [ADR 0023](0023-public-demo-on-vercel-and-neon.md) named
- **Date:** 2026-12-31
- **Decider:** JCesarC

## Context

The first spec named Next.js for an optional local interface, and the plan of the public site kept
it without comparing it with anything. No code of the site exists yet.

The site does not need a server of its own. In M3 the examples are files, and in M4 the data and the
sign-in come from FastAPI.

## Decision

- **React with Vite and TypeScript**, in `web/`. The build is static files.
- **M3 publishes only those files** on Vercel. There is no API to serve them yet, and one is not
  created for that.
- **From M4, the FastAPI application serves the same build**, next to its routes under `/api`.
  [FastAPI can serve a built frontend](https://fastapi.tiangolo.com/tutorial/frontend/), and
  [Vercel sends those files from its CDN](https://vercel.com/docs/frameworks/backend/fastapi).
- **No router and no library of components in M3**, which has two kinds of page. M4 adds what its own
  pages need.

## Options considered

| Option | Why not |
| --- | --- |
| Next.js | Its server, its routes for an API and its rendering for each request would not be used, and M4 would have two servers. It gives HTML for each page, which helps search engines and link previews, and it is asked for in many postings |
| HTML written by FastAPI | One language less, but it needs a server in M3, and the interface of M4 changes while a CV is made |

## Consequences

- One origin in M4: the session cookie of [ADR 0025](0025-our-own-sign-in-with-google-and-github.md)
  needs no rules between domains.
- The same container can serve the site and the API on Cloud Run or on AWS. Its image then needs a
  step that builds the site.
- Every address answers with the same HTML, so all the examples share one title and one preview when
  their link is shared, and the page needs JavaScript.
- The documentation of Vercel does not show how to build a Vite site in the deployment of a FastAPI
  application. The first task of M4, which measures the time of a CV, tries it too. If it does not
  work, the site and the API stay as two projects of Vercel under one domain.
