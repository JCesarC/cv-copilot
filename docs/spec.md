# CV Copilot — Specification

| Field | Value |
| --- | --- |
| Status | Draft 0.1 |
| Maintainer | JCesarC |
| Last updated | 2026-12-21 |
| Repository | `cv-copilot` |

## 1. Summary

Tailoring a CV to each job posting takes hours: choosing which achievements to highlight, which technologies to show and in what order, without overstating anything.

CV Copilot keeps a master profile of verified facts and produces, in minutes, a CV tailored to a posting where every line traces back to the facts it came from. Nothing is invented: a deterministic validator and an LLM judge check every draft, and the maintainer approves the final diff before anything is sent.

Positioning: **fact-grounded tailoring with evaluation**, not a CV generator and not a mass-application tool.

## 2. Goals

- **G1 — Speed:** a tailored CV (PDF and Markdown) for a posting in under 10 minutes of human time.
- **G2 — Zero unsupported claims:** every number, technology, company, title and date in the output exists in the fact base.
- **G3 — Coverage report:** each requirement of a posting is marked covered, partial or gap, with the facts behind it.
- **G4 — Versioned applications:** the exact CV sent to each company is stored and reproducible.
- **G5 — Two interfaces:** a CLI, and an MCP server usable from any MCP client (for example, Claude Desktop or Claude Code).

## 3. Non-goals

- Automatic applications or bulk generation.
- Writing new achievements, inflating metrics or adding skills that are not in the fact base.
- Scraping LinkedIn.
- A multi-user SaaS in this version.

## 4. Core concepts

| Concept | Definition |
| --- | --- |
| Fact | One achievement or responsibility with context, metrics, technologies, company, dates and evidence (link, repository or document). |
| Variant | A phrasing of a fact that the maintainer approved for a role angle: backend, cloud, AI or full stack. |
| Posting | A job description (pasted text or URL) with company, title, seniority and location. |
| Requirement | A must-have or nice-to-have skill or experience extracted from a posting. |
| Coverage | The mapping from a requirement to facts, with status covered, partial or gap. |
| CV version | A rendered CV tied to a posting; each line is linked to the fact IDs it came from. |
| Application | What was sent, when and through which channel, with its current status. |

## 5. Data model (PostgreSQL + pgvector)

| Table | Main columns |
| --- | --- |
| `facts` | id, company, role_title, start_date, end_date, summary, context, metrics (jsonb), evidence (jsonb), tsv (tsvector), embedding (vector) |
| `fact_variants` | id, fact_id, angle, text, approved_at, embedding (vector) |
| `technologies` | id, name, aliases (text[]) |
| `fact_technologies` | fact_id, technology_id |
| `postings` | id, source, url, company, title, seniority, raw_text, fetched_at |
| `requirements` | id, posting_id, kind (must, nice), text, technologies (text[]), embedding (vector) |
| `coverage` | requirement_id, fact_id, status, score, rationale |
| `cv_versions` | id, posting_id, template, language, markdown, pdf_key, status (draft, approved, sent), created_at |
| `cv_lines` | id, cv_version_id, section, position, text, fact_ids (uuid[]) |
| `applications` | id, posting_id, cv_version_id, applied_at, channel, status, notes |

Retrieval is hybrid: PostgreSQL full-text search and pgvector cosine similarity, merged with reciprocal rank fusion (RRF).

## 6. Pipeline

```mermaid
flowchart TD
  P["Job posting<br/>text or URL"] --> A["Analyze<br/>requirements, structured output"]
  A --> R["Retrieve facts<br/>full-text + pgvector, RRF"]
  R --> C["Coverage<br/>covered / partial / gap"]
  C --> S["Select and order facts<br/>role template"]
  S --> D["Draft lines<br/>from approved variants"]
  D --> V{"Deterministic<br/>validator"}
  V -->|fail| D
  V -->|pass| J{"LLM judge<br/>meaning preserved?"}
  J -->|fail| D
  J -->|pass| O["Render PDF with Typst<br/>diff vs base CV"]
  O --> H["Maintainer approval"]
  H --> L["Store CV version<br/>and application"]
```

- The pipeline is a LangGraph state machine with at most two retries per line. Lines that still fail are dropped and listed in the result.
- Drafting uses approved variants verbatim whenever possible. Constrained rewrites can only shorten or reorder; they never add information.
- Posting ingestion: pasted text, or URLs from Greenhouse, Lever and Ashby through their public job board APIs. No LinkedIn scraping.

## 7. Validation rules (non-negotiable)

1. Every CV line references at least one fact ID.
2. Numbers (percentages, amounts, counts, durations) must match a metric in the referenced facts.
3. Technologies must exist in the referenced facts (alias-aware).
4. Companies, titles and dates must match the referenced facts.
5. The LLM judge compares each line with its facts and rejects changes in meaning (for example, "led" where the fact says "contributed").
6. A CV version can only be marked approved after the maintainer reviews its diff against the base CV.

## 8. Interfaces

- **CLI (M0):** `copilot ingest-facts`, `copilot analyze <posting>`, `copilot generate <posting> --template backend --lang en`, `copilot approve <cv_id>`, `copilot log-application`.
- **MCP server (M1):** tools `search_facts`, `analyze_posting`, `coverage_report`, `generate_cv`, `validate_cv`, `record_application` and `gap_radar`. The server does not trust the model: every tool validates its inputs and outputs server-side.
- **REST API and web UI (M3, optional):** FastAPI endpoints for a Next.js interface with the diff, approvals and an applications dashboard.

## 9. Evaluation

- **Golden cases:** real tailoring sessions converted into anonymized cases (posting, expected facts, approved lines). The public repository uses only the fictional profile.
- **Metrics:** unsupported claims (must be 0), requirement extraction F1, coverage accuracy, fact selection precision@k against the golden cases, judge agreement with human labels, and ATS readability checks (text extractable from the PDF, single column, standard headings).
- **CI:** evals run on changes to prompts, the pipeline or the validators, and block the merge on any unsupported claim or on a metric drop beyond its threshold.

## 10. Privacy

- Real personal data lives only on the maintainer's machine: the local database and a `private/` folder listed in `.gitignore`.
- The repository ships a fictional profile and fictional postings for demos, tests and evals.
- PDFs with real data are never committed. The demo environment uses only the fictional profile.

## 11. Infrastructure

- **Local:** Docker Compose with PostgreSQL 16 and pgvector; Typst CLI.
- **Demo environment (M1):** AWS with Terraform. A private S3 bucket for PDFs (served through presigned URLs) and the API on ECS Fargate or Lambda; the database option (RDS or Aurora Serverless v2) is decided in an ADR. Seeded with the fictional profile.
- **CI/CD:** GitHub Actions with OIDC to AWS; no long-lived keys.
- **Observability (M2):** OpenTelemetry traces per posting, with tokens, cost and latency for each LLM call, following the GenAI semantic conventions.

## 12. Tech stack

- Python 3.12+, uv, FastAPI, the official MCP Python SDK, LangGraph, Anthropic API (Claude), Pydantic v2, Typer.
- SQLAlchemy 2 with Alembic migrations, psycopg 3, pgvector; the embeddings provider is chosen in an ADR.
- Typst for PDF rendering.
- pytest, ruff, mypy; Terraform; GitHub Actions.
- Optional: Next.js for the web UI; SQS or Kafka for the gap radar.

## 13. Repository layout

```text
cv-copilot/
  src/copilot/
    cli.py
    mcp/            # MCP server and tools
    pipeline/       # LangGraph graph and nodes
    retrieval/      # full-text search, pgvector and RRF
    validation/     # deterministic validators and LLM judge
    render/         # Typst rendering
    db/             # SQLAlchemy models and Alembic migrations
    api/            # FastAPI (M3)
  templates/        # Typst CV templates per role
  data/sample/      # fictional profile and postings
  private/          # real data (git-ignored)
  evals/
  infra/            # Terraform
  docs/
    spec.md
    adr/
  tests/
```

## 14. Milestones and acceptance criteria

| Milestone | Scope | Acceptance criteria |
| --- | --- | --- |
| M0 — Facts and CLI | Schema and migrations, fictional profile, import of the maintainer's real CVs into the local fact base, CLI that turns a posting into a validated PDF | A real posting produces a validated PDF; zero unsupported claims on the sample set |
| M1 — MCP, evals and demo | MCP server tools, golden cases, application log, Terraform demo environment | An application is generated and recorded from an MCP client; evals pass in CI; the demo environment works with the fictional profile |
| M2 — Quality gates and observability | CI blocks eval regressions; OpenTelemetry traces with cost per posting | A deliberate prompt regression fails CI; traces show tokens, cost and latency per posting |
| M3 — Web and gap radar (optional) | Next.js diff and approval UI, applications dashboard, gap radar across postings | The radar lists the most frequent missing technologies across the last N postings |

## 15. Development workflow

- One task, one branch, one pull request.
- The maintainer reviews every pull request and merges it with squash and merge.
- Branches follow `<type>/<milestone>-<short-description>` from `main`, with Conventional Commits.
- Every pull request explains what changes, how to test it and its risks; CI must be green before merging.
- Architecture decisions are recorded as ADRs in `docs/adr/`.

## 16. Risks and open questions

- **Perception:** "AI CV" tools feed application spam. Mitigated by the no-invention rule, human approval and the absence of any bulk mode.
- **Judge reliability:** an LLM judge can miss subtle changes in meaning. Deterministic checks run first, human approval runs last, and the judge is calibrated against human labels.
- **ATS readability:** template design can break text extraction. Every template is tested for extractable text.
- **Open questions:** the demo database option; the embeddings provider; cover letters and recruiter messages (post-MVP).

## 17. Demo plan

A two-minute video: paste a posting → coverage report → generated CV with line-to-fact links → the validator rejecting an invented number → approved PDF and logged application.
