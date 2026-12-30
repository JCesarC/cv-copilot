# ADR 0024: A deployed demo may compute embeddings with Cloudflare Workers AI

- **Status:** Accepted when the pull request that adds it is merged. It amends
  [ADR 0001](0001-local-embeddings.md) for the public demo only
- **Date:** 2026-12-30
- **Decider:** JCesarC

## Context

ADR 0001 runs the embedding model inside the process, so that facts never reach a second company.
That model is what keeps the API out of a small function ([ADR 0023](0023-public-demo-on-vercel-and-neon.md)).
The public demo holds fictional facts, and the text that visitors paste.

## Decision

- **A second `Embedder`**, chosen by configuration, calls
  [`qwen3-embedding-0.6b` on Workers AI](https://developers.cloudflare.com/workers-ai/models/qwen3-embedding-0.6b/),
  with the same instruction for requirements.
- **Local stays the default**, and the only one for the maintainer's own data. FastEmbed becomes an
  optional dependency that the deployed demo does not install.
- **Vectors of the two are never mixed.** The local model is a quantized build, so its vectors are
  not the same. Each database is filled and searched with one of them.
- **Retrieval is compared first**, on the sample set and the golden cases. A worse result stops the
  change.

## Options considered

| Option | Why not |
| --- | --- |
| Another embedding model or provider | A second model to evaluate, when the same one is offered |
| Full-text search only | Misses paraphrases and Spanish requirements (ADR 0001) |

## Consequences

- The posting text reaches Cloudflare, and the privacy notice says so.
- The free plan gives [10,000 neurons a day, about 9 million tokens of this
  model](https://developers.cloudflare.com/workers-ai/platform/pricing/), and fails past that instead
  of charging.
- One more account and secret.
