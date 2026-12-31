# ADR 0023: The public demo runs on Vercel and Neon, and AWS stays as evidence

- **Status:** Accepted when the pull request that adds it is merged. It changes what
  [ADR 0020](0020-demo-on-fargate-and-aurora.md) is for, not what it describes
- **Date:** 2026-12-30
- **Decider:** JCesarC

## Context

ADR 0020 describes a demo of the MCP server that is turned on by hand. The demo that the
maintainer wants to show is the finished product: a landing page and a web interface that anybody
can open at any time, at little or no cost while nobody uses it. The AWS description is finished
and is worth showing too.

The API does not fit a small free function with the local embedding model: the model takes 1.1 GB
on disk, and the process about 1.9 GB of memory. Without FastEmbed and ONNX Runtime, the installed
application took about 330 MB and about 220 MB of memory when idle (measured once on commit
1981d3b; generating a CV was not measured).

## Decision

- **The site ships first (M3), with finished examples** and no server behind it. The API, the
  databases and the accounts come in M4.
- **Vercel Hobby** serves the site ([ADR 0027](0027-the-site-is-react-built-with-vite.md)) and the
  FastAPI application. It allows
  [500 MB for a Python function, 2 GB of memory and 300 seconds](https://vercel.com/docs/functions/limitations).
- **Neon free** holds the databases: [1 GB and 100 compute hours a month for a project, and it
  sleeps after five minutes](https://neon.com/faqs/free-plan-limits-and-quotas).
- **Embeddings come from a hosted API** when deployed ([ADR 0024](0024-hosted-embeddings-when-deployed.md)).
- **A CV is generated inside one request**, which streams its progress, and its state is in the
  database. The first task of M4 measures how long it takes.
- **Cloud Run is the second option**, if a CV does not fit in 300 seconds or the application does
  not run as a function. It takes the existing Dockerfile.
- **AWS is applied once**, at the end of M4, for a few hours. The evidence is kept and the
  environment destroyed.

## Options considered

| Option | Why not |
| --- | --- |
| Keep AWS always on | About US$88 to 131 a month (estimate from ADR 0020 and its hourly prices) |
| A virtual server | A fixed monthly price with the database included, and the maintainer has to patch and watch it |
| Cloud Run as the first option | Works with fewer changes, but splits the project between two providers. It stays as the second option |
| AWS Amplify | [Its server side runs Node.js](https://docs.aws.amazon.com/amplify/latest/userguide/ssr-supported-features.md), not Python |
| Keep the local model in the function with [large functions](https://vercel.com/docs/functions/limitations#large-functions-beta) | A beta, 1.9 GB of memory out of 2 GB, and a slow first request |

## Consequences

- US$0 a month while the demo stays inside the free plans. The model calls are apart and capped.
- One application and one set of checks, with two ways to package them: the Dockerfile for AWS and
  Cloud Run, and Vercel's own Python build.
- A function has no disk to keep files on, so the PDF is returned by the request that makes it, and
  an earlier one is rendered again from the stored lines.
- The first request after a while is slower, while the function and the database wake up.
- Vercel pauses a Hobby account that goes over its
  [included usage](https://vercel.com/docs/plans/hobby).
