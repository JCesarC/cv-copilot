# ADR 0001: Local embeddings with FastEmbed and Qwen3-Embedding-0.6B

- **Status:** Accepted when the pull request that adds it is merged
- **Date:** 2026-12-22
- **Decider:** JCesarC

## Context

Retrieval combines PostgreSQL full-text search with vector similarity in pgvector ([spec, section 5](../spec.md#5-data-model-postgresql--pgvector)). The vectors come from facts, variants and posting requirements, so the embedding model reads the whole fact base.

What the choice has to satisfy:

- **Privacy.** The spec accepts sending facts to the Anthropic API for drafting and judging. Embeddings should not add a second company that receives them.
- **Two languages.** CVs are in English by default and in Spanish on request, and postings can arrive in either language. A Spanish requirement has to find an English fact, and the reverse.
- **Small scale.** One user, a few hundred facts and about 20 requirements per posting. Quality matters more than throughput.
- **Public portfolio.** The repository may become public, so a standard open-source license is preferable.

Anthropic [does not offer an embedding model](https://platform.claude.com/docs/en/build-with-claude/embeddings), so a second component is needed in any case.

## Decision

- Run embeddings in the Python process with [FastEmbed](https://github.com/qdrant/fastembed), which uses ONNX Runtime and needs neither PyTorch nor a GPU.
- Use the quantized `Qwen/Qwen3-Embedding-0.6B-Q` model (Apache 2.0, 1024 dimensions, about 1.1 GB). Vector columns are `vector(1024)`.
- Prefix every query with the instruction below, and embed facts and variants without a prefix. `query_embed` in FastEmbed 0.10.0 does not add the prefix for this model, so our code has to.

  ```text
  Instruct: Given a job requirement, retrieve the career facts that support it
  Query:<requirement text>
  ```

- Compare vectors with an exact scan and cosine distance. At a few hundred rows, an HNSW or IVFFlat index would add tuning and could miss results for no useful gain in speed.

## Options considered

| Option | Why not |
| --- | --- |
| Hosted API, for example Voyage AI | Sends every fact to another company, and needs another key and account |
| `sentence-transformers` with PyTorch | Same local privacy, but a much larger dependency |
| Full-text search only | Misses paraphrases and cannot match a Spanish requirement to an English fact, except on shared technology names |
| Another FastEmbed model | See the comparison below |

### Comparison

12 fictional facts and 12 requirements, each written in English and Spanish. For each requirement, one fact is the right answer. r@1 is the share of requirements whose right fact came first; r@3, the share where it was in the top three. Each cell shows r@1 / r@3.

| Model | License | Dimensions | EN → EN | ES → EN | EN → ES | ES → ES | 48 texts, 4-core CPU |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Qwen3-Embedding-0.6B-Q** | Apache 2.0 | 1024 | 1.00 / 1.00 | 0.83 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 6.6 s |
| embeddinggemma-300m | Gemma terms | 768 | 1.00 / 1.00 | 0.92 / 1.00 | 0.92 / 1.00 | 0.83 / 1.00 | 1.1 s |
| paraphrase-multilingual-mpnet-base-v2 | Apache 2.0 | 768 | 0.75 / 0.92 | 0.75 / 0.92 | 0.67 / 0.83 | 0.75 / 0.83 | 0.6 s |
| multilingual-e5-large | MIT | 1024 | 0.58 / 0.92 | 0.75 / 0.92 | 0.67 / 0.83 | 0.67 / 0.83 | 2.5 s |
| paraphrase-multilingual-MiniLM-L12-v2 | Apache 2.0 | 384 | 0.75 / 0.83 | 0.75 / 0.83 | 0.58 / 0.75 | 0.67 / 0.83 | 0.3 s |
| bge-small-en-v1.5 (English only) | MIT | 384 | 0.58 / 0.67 | 0.33 / 0.50 | 0.50 / 0.58 | 0.58 / 0.67 | 0.3 s |

This is a smoke test, not a benchmark: one requirement is worth 0.08, and the same author wrote the facts and the requirements. It is enough to discard the lower four. It does not separate the top two, which tie on r@3.

Between those two, Qwen3 wins on license. EmbeddingGemma is distributed under the [Gemma Terms of Use](https://ai.google.dev/gemma/terms), which carry use restrictions that have to be passed on when redistributing the model. The price of choosing Qwen3 is speed.

## Consequences

- Facts, variants and requirements never leave the machine for indexing or search. Only the first model download needs the network.
- Embedding is slow on CPU: up to 0.6 s for a single text and about 0.14 s per text in a batch. A posting takes a few seconds, which fits the 10-minute goal. Requirements should be embedded in one batch.
- The process uses about 1.9 GB of memory. The M1 demo environment has to be sized for it, which counts against Lambda.
- CI has to cache the model. Anonymous downloads from Hugging Face are rate limited, which already happened while running this comparison.
- Changing the model means a migration, because the dimension is part of the column type, and embedding every row again. With a few hundred rows that takes minutes.

## When to revisit

- The M0 sample set or the M1 golden cases show the right facts missing from the top results.
- Embedding time or memory becomes a problem in CI or in the demo environment. EmbeddingGemma is the first alternative to try.
