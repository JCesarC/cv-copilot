# CV Copilot — Specification

| Field | Value |
| --- | --- |
| Status | Draft 0.28 |
| Maintainer | JCesarC |
| Last updated | 2026-12-31 |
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
- **G6 — Public site (M3 and M4):** anyone can see on the web what the project does, and with an account try it on a fictional profile with a real posting.

## 3. Non-goals

- Automatic applications or bulk generation.
- Writing new achievements, inflating metrics or adding skills that are not in the fact base.
- Scraping LinkedIn.
- A multi-user SaaS in this version. The accounts of M4 only let a visitor try the fictional profiles.

## 4. Core concepts

| Concept | Definition |
| --- | --- |
| Fact | One verifiable statement about the maintainer: an achievement, a responsibility, a project, a degree, a certification, a course or a spoken language, with its context, metrics, technologies, organization, dates and evidence (link, repository or document). |
| Verified fact | A fact the maintainer has confirmed. Only verified facts can be retrieved, cited or rendered. |
| Project | Something the maintainer built outside a job. It shows skills, and it is not work experience. |
| Variant | A phrasing of a fact in one language, for a role angle (backend, cloud, AI or full stack) or for any angle. The maintainer approves each variant separately, so approving the English one says nothing about the Spanish one. |
| Headline | What the maintainer does, printed under the name: one for each role and language, with the facts it rests on. It names the work, not a job that was held. The maintainer writes and approves it, and no model changes it. |
| Summary | The opening of a CV for one role (software, backend, cloud, AI or full stack) in one language, with the facts it rests on. The maintainer writes and approves it, and no model changes it. |
| Base CV | The maintainer's own CV in one language. It is the source of the contact details, education and certifications, and the reference for the approval diff. |
| Posting | A job description (pasted text, or the link of a supported job board) with company, title, seniority and location. |
| Requirement | A must-have or nice-to-have skill or experience extracted from a posting. |
| Coverage | The status of a requirement (covered, partial or gap) and the facts that support it. A gap has no facts. |
| CV version | A rendered CV in one language, tied to a posting; each line is linked to the fact IDs it came from. |
| Application | What was sent, when and through which channel, with its current status. |

## 5. Data model (PostgreSQL + pgvector)

| Table | Main columns |
| --- | --- |
| `profile` | id, full_name, email, phone, location, links (jsonb); a single row |
| `base_cvs` | id, language (en, es), markdown, source_sha256, is_active, imported_at |
| `facts` | id, kind (achievement, responsibility, project, education, certification, course, spoken_language), language (en, es), organization, title, start_date, end_date, expires_on, date_precision (year, month, day), summary, context, metrics (jsonb), evidence (jsonb), highlight, source (import, cli, mcp), verified_at, tsv (tsvector), embedding (vector(1024)) |
| `fact_variants` | id, fact_id, language (en, es), angle, title, text, approved_at, embedding (vector(1024)) |
| `role_texts` | id, section (headline, summary), role, language (en, es), text, approved_at; one for each section, role and language |
| `role_text_facts` | role_text_id, fact_id |
| `technologies` | id, name, aliases (text[]), category (languages, backend, frontend, databases, cloud_devops, ai; null for the usual one) |
| `fact_technologies` | fact_id, technology_id |
| `postings` | id, source (pasted, greenhouse, lever, ashby), url (null if pasted), company, title, seniority, location, raw_text, fetched_at |
| `requirements` | id, posting_id, kind (must, nice), text, technologies (text[]), embedding (vector(1024)) |
| `coverage` | requirement_id, status (covered, partial, gap), rationale |
| `coverage_facts` | requirement_id, fact_id, score |
| `cv_versions` | id, posting_id, base_cv_id, template, language (en, es), markdown, pdf_key, status (draft, approved, sent), created_at, approved_at |
| `cv_lines` | id, cv_version_id, section, position, text, fact_ids (uuid[]), variant_ids (uuid[]), status (accepted, dropped), attempts, rejection (jsonb) |
| `applications` | id, posting_id, cv_version_id, applied_at, channel, status (applied, interviewing, offer, rejected, withdrawn), notes |

Rules the schema has to support:

- **Education, certifications, courses and spoken languages are facts**, not separate tables. They get the same evidence, retrieval, coverage and validation as work experience, and adding a course later is adding one row. `organization` is the employer, school or issuer, and `title` is the job title, degree or certificate name.
- **Projects are a kind of their own**, not work with a different label. A project needs a `title` and a `start_date`, and its `organization` is optional, for example the school or the community it was built for. See [ADR 0006](adr/0006-projects-are-not-work-experience.md).
- **Dates depend on `kind`.** For work and projects, `end_date` is null while they are current. For education and courses, a null `end_date` means in progress, and the line must not present them as completed. For a certification, `end_date` is the issue date and `expires_on` is optional. Spoken languages have no dates and no organization. Work and projects need a `start_date` and a certification needs its issue date, because a missing date would read as current or in progress.
- **A fact never claims more date than is known.** CVs often give only a month or a year. `date_precision` is the precision of the least precise date of the fact, and the unknown part of every date is stored as 1. A line must not show more than that: a fact dated "2022" cannot become "January 2022".
- **Metrics are typed.** Each entry of `metrics` has a kind (percentage, amount, count, duration), an exact decimal value, a unit and a label that says what was measured. An amount carries its currency code and a duration its unit. "From 800 ms to 200 ms" is two metrics.
- **Evidence** entries have a kind (link, repository, document) and a reference, which is a URL unless the kind is document.
- **`profile` is not a source of claims.** The template prints it as the CV header. It produces no `cv_lines`, so rule 1 in section 7 does not apply to it.
- **Verification.** `verified_at` is null until the maintainer confirms the fact, whatever its `source`. Retrieval ignores unverified facts.
- **Editing ends an approval.** A variant is approved as one text for one fact. When the text or the fact changes, `approved_at` goes back to null. The same happens to a headline or a summary when its text, its list of facts or any of those facts changes. New evidence and the `highlight` mark are the exceptions, because they say nothing new. Embeddings of edited text are cleared.
- **One vocabulary of technologies.** Every name and alias belongs to a single technology, so rule 3 in section 7 has one answer for each term. A name that only unverified facts use is not part of it for the checks, so that a proposal cannot change what they say about a CV.
- **Language.** `facts.language` is the language the fact was recorded in and selects its text search configuration. `fact_variants.title` holds the localized title when it differs from the recorded one. Each language has at most one active base CV.
- **Coverage.** Each requirement has exactly one `coverage` row. Its supporting facts, if any, are in `coverage_facts`.
- **Approval and applications.** Approving a CV stores the base CV it was compared with. An application takes its posting from the CV, and turns the CV from approved to sent, so each version is sent once. Its status and notes can change later, in any order, and only the current values are stored.
- **Dropped lines** are stored with status `dropped`, no position, and the rule and reason in `rejection`. They are never rendered.

Retrieval is hybrid: PostgreSQL full-text search and pgvector cosine similarity, merged with reciprocal rank fusion (RRF); see [ADR 0003](adr/0003-hybrid-search-with-rrf.md). Embeddings are computed locally; see [ADR 0001](adr/0001-local-embeddings.md).

- The word search covers the title, organization, summary and context of a fact, plus the names and aliases of its technologies. The vector search uses the closest of the fact and its approved variants.
- Each requirement gets the first facts of the merged ranking, plus every other verified fact that used a technology that the requirement names. When many facts share a technology, the ranking cannot tell which one is the best evidence.
- Embeddings that are missing, because a row is new or was edited, are computed at the start of a search. Importing facts does not need the embedding model.
- **Retrieval orders facts; it does not judge them.** There is always a nearest fact, even for a requirement that nothing supports, so the coverage step decides between covered, partial and gap by reading the facts. It must not use a score threshold.

## 6. Pipeline

```mermaid
flowchart TD
  P["Job posting<br/>pasted text; URL from M1"] --> A["Analyze<br/>requirements, structured output"]
  A --> R["Retrieve facts<br/>full-text + pgvector, RRF"]
  R --> C["Coverage<br/>covered / partial / gap"]
  C --> S["Select and order facts<br/>role template"]
  S --> D["Draft lines<br/>approved text, shorter only to save room"]
  D --> V{"Deterministic<br/>validator"}
  V -->|fail| D
  V -->|pass| J{"LLM judge<br/>meaning preserved?"}
  J -->|fail| D
  J -->|pass| K["Restore approved texts<br/>where the page allows"]
  K --> O["Render PDF with Typst<br/>diff vs base CV"]
  O --> H["Maintainer approval"]
  H --> L["Store CV version<br/>and application"]
```

- The pipeline is a LangGraph state machine with at most two retries per line. Lines that still fail are dropped and listed in the result. Accepted lines are not drafted or judged again.
- **Coverage:** a model reads the facts that the search found for each requirement and decides between covered, partial and gap. Code discards any fact that the search had not found, and a requirement left without facts is a gap. The model names every fact that shows the requirement, not only the best one, because the selection works with that list. Generating again replaces the coverage of the posting. A project never adds years of experience: the model does not see its dates. By itself, it covers a requirement of professional experience partially at most.
- **Selection** is done by code, so the same coverage gives the same CV. A fact gets points for each requirement it supports, and must-have requirements count more. Each job shows at most five lines, chosen one at a time: each time that a requirement was already shown, one more proof of it is worth half, so that different strengths go before repeated ones. In a requirement that names technologies, each one is shown apart, and a line that names none of them is worth half, because its proof is not visible in the CV. Each fact that the summary cites counts as one more nice-to-have, so that the lines prove what the summary says. The maintainer can mark work or a project with `highlight`, which counts like one more covered must-have, because coverage cannot tell how strong an achievement is. See [ADR 0019](adr/0019-the-maintainer-marks-the-strengths.md). A job that has little to do with the posting keeps up to three lines, so that no job disappears. Projects are different, because one that is missing leaves no hole: two appear, the ones that add the most to what the jobs show, with up to three lines each. The ones that name a technology of a must-have that no line names yet go first. The only evidence of a must-have requirement appears whatever the limits say, and a project does not count as such if a job shows the same. Education and languages always appear. The result lists the relevant facts and the projects that were left out. See [ADR 0009](adr/0009-show-each-strength-once.md).
- **Phrasing:** when a fact has several approved variants, the CV uses the one that names more of the technologies of the posting, and then the one written for the role.
- **Drafting** keeps the approved text of a line. A model is asked for another one only when that text fails a check, or when the CV takes more than a page with the approved texts and a shorter line can save room. Constrained rewrites can only shorten or reorder; they never add information. Only experience and project lines are shortened for room, and the last try is the approved text itself. A shorter line keeps every number and technology (rule 8). See [ADR 0005](adr/0005-draft-only-with-approved-words.md).
- **Restoring:** when every line is decided, a rewritten line gets its approved text back if the CV does not get a page longer with it. The lines are tried in the order of the CV, so if there is not room for all of them, the ones that are read first win. The approved text passes the rules and the judge before it goes back, and one that failed them is not tried again. The result lists the rewritten lines that are left, each with its reason. See [ADR 0010](adr/0010-keep-the-approved-text-when-it-fits.md).
- **Skills** are one line written by code: the technologies of verified work facts and projects, the ones that the posting names first and spelled as it spells them. The rest are ordered by how many facts use them and by the best requirement that those facts support, because a posting that asks for automated tests may name no tool. The line holds 25 names, and always the ones that the posting names. The checks read up to 40, and code prints the ones that fit in the page once the other lines are final. A technology that was used in both cites the job. The technologies of a course stay with the course. They are names, so they need no variant and no translation.
- **Skill groups:** the section is printed as one row for each group: Languages, Backend, Frontend, Databases, Cloud & DevOps and AI, in that order. Each technology is in one group. Code has the usual group of common names, the maintainer can choose another in the profile file, and a name without a group is printed under Other and listed in the result. Inside a group, the names keep the order of the skills line. Grouping happens at rendering: the line that the rules check and the database stores is still one list. See [ADR 0017](adr/0017-group-skills-when-printing.md).
- **Role:** it decides the headline, the summary and which phrasing of a fact goes first. The title of the posting names it: code looks for full stack, backend, AI and cloud, in that order, and otherwise it is software. The maintainer can choose another.
- **Headline:** the approved headline of the role goes under the name, word for word, with the same checks, the same single try and the same warning as the summary. Its facts do not change the selection of lines. See [ADR 0013](adr/0013-a-headline-names-the-work.md).
- **Summary:** the CV opens with the approved summary of the role, word for word. A summary that a check rejects is dropped without a retry, because its text cannot change. Without an approved one for the role and the language, the CV has no summary and the result says why. See [ADR 0007](adr/0007-summaries-are-written-by-the-maintainer.md).
- **Language:** CVs are in English by default. Spanish is generated only when the maintainer asks for it with `--lang es`. The pipeline never translates: except for the skills, a line can only come from a variant, a headline or a summary approved in the language of the CV. Facts without one are left out and listed in the result, so the maintainer can write and approve the missing variant.
- **Base CV:** the diff uses the active base CV in the same language. If there is none, every line is shown as new.
- **Diff:** it compares content and not positions, because a tailored CV reorders its lines on purpose. Each line is paired with the most similar one of the base CV and shown as equal, changed or new, and what only the base CV has is listed at the end. A line under another job is a change, even with the same words. Case, a final period and the way to write a range of dates are not. See [ADR 0008](adr/0008-approve-by-content-and-check-again.md).
- **Analysis:** the title, the company and every requirement are excerpts of the posting, in its language. Code discards whatever the posting does not say, and the maintainer sees what was discarded. A list item is one requirement even if it names several things: coverage can mark it as partial. See [ADR 0004](adr/0004-quote-the-posting.md).
- **Rendering:** a line carries only its own text. The section heading, job title, organization and dates around it are printed from the facts the line cites, so no model writes them.
  - `cv_lines.section` is one of `headline`, `summary`, `skills`, `experience`, `projects`, `education`, `credentials` (certifications and courses) and `languages`. They are printed in that order, except for two that go in the header: the headline, under the name, and the languages, in one line below the contact details. Projects, education, credentials and languages only take facts of their own kinds, and experience only takes work.
  - Lines of the same job are grouped, with the current or latest job first. Different dates or titles are different jobs. Projects are grouped in the same way, and keep the order of selection. A line that cites two jobs or two projects, or an unverified fact, stops the rendering.
  - Dates show months at most and follow `date_precision`. Without an end date, work and projects read "Present", and education and courses read "In progress", and a certification always shows its expiry date if it has one. Lines and variants should not repeat these dates.
  - The Markdown uses the layout of the base CV, so that the diff compares content.
  - A PDF is only produced if a parser can recover its text: a character that the font cannot draw is an error.
  - Contact details are a separate input of the renderer. The rendered Markdown and PDF contain them, so neither is ever part of a prompt.
- **Posting ingestion:** pasted text, or since M1 a link to one posting on Greenhouse, Lever or Ashby, read through their public job board APIs. The given address is only parsed: the request goes to the API of the board, and follows no redirect. See [ADR 0016](adr/0016-read-postings-from-job-board-apis.md). No LinkedIn scraping.
  - A link is analyzed and stored like pasted text: the title, then the company and the location when the board states them, then the description without its HTML. The title, company and location of the board replace the ones that the model read.
  - A stored link is not read again, so it still works after the company closes the posting. `analyze --again` reads it again.
  - A link of another site, or a posting that the board no longer has, is an error that asks for the text.

## 7. Validation rules (non-negotiable)

1. Every CV line references at least one verified fact ID.
2. Numbers (percentages, amounts, counts, durations) must match a metric in the referenced facts.
3. Technologies must exist in the referenced facts (alias-aware).
4. Organizations, titles and dates must match the referenced facts, and dates must not be more precise than the fact. A title may also match the localized title of an approved variant of those facts.
5. The LLM judge compares each line with its facts and rejects changes in meaning (for example, "led" where the fact says "contributed").
6. A CV version can only be marked approved after the maintainer reviews its diff against the base CV. Just before the review, rules 1 to 4 and 7 run again with the facts as they are now.
7. Every line must cite variants of the referenced facts that are approved in the language of the CV, and can only use their words. There are three exceptions, which cite no variant: the skills line can only list technologies of its facts, and the headline and the summary have to be the approved ones, word for word and with their facts.
8. A draft that shortens a line must keep the numbers and the technologies of the approved text. The exception is a line whose approved text was itself rejected, because the part to cut can be one of them.

Rules 2 to 4 also run when a variant is submitted for approval, and rules 1 to 4 when a headline or a summary is, so an unsupported number cannot enter through them.

How the deterministic rules read a line. When in doubt they reject it: a rejected line is drafted again, an invented claim reaches a company. The reasons are in [ADR 0002](adr/0002-reject-what-the-facts-do-not-show.md).

- **Rule 1:** every cited fact must exist and be verified. One valid ID does not cover for a wrong one.
- **Rule 2** compares a number together with what it measures: "40%", "40 ms", "$40" and "40 services" are different claims. A bare "$" means US dollars; other currencies need their code ("$1,200 MXN"). What a count counts is left to the judge.
- **Rule 3** recognizes the technologies of the whole fact base and the ones the posting asks for.
- **Names:** any other word that looks like a name (a capital letter inside a sentence, an acronym, a mixed-case word) must appear in the cited facts. This is how an unknown employer or technology is caught.
- **Titles** must match whole: neither adding nor dropping "Senior" is allowed. A position in lower case ("backend engineer") is a description, also when it opens a summary, and the judge decides whether the facts show it.
- **Headlines** are the one exception to rule 4, because they say what somebody does and not which job they held. They can use a closed list of words for a field and a kind of work ("Backend Engineer", "Full Stack Developer") without any fact having that title. Every other word has to be in the cited facts, also the first one, and a level ("Senior") or another position ("Manager", "Architect") only passes as part of an exact title of one of them.
- **Ranges:** both ends of a date range must belong to the same organization and title, so that two jobs cannot add up to a longer one. A four-digit number such as 2000 reads as a year; quantities take a separator (2,000).
- **Rule 7:** a line can add articles, prepositions and "and" to the words of its variants, and nothing else.
- **Rule 8** only runs while drafting. It protects the value of a line and not its truth, so an older CV that breaks it can still be approved.
- **Rule 5:** the judge sees each line with its facts, and not the posting. A line without a clear verdict is rejected.
- **Left to the judge (rule 5):** what a draft changes by cutting or moving words, numbers written as words ("doubled", "five engineers"), a real number attached to the wrong thing, and an unknown one-word name that opens a sentence, which looks the same as a verb.

## 8. Interfaces

- **CLI (M0):** `copilot ingest-facts <file>`, `copilot approve-variant <variant_id>`, `copilot approve-headline <headline_id>`, `copilot approve-summary <summary_id>`, `copilot analyze <posting>`, `copilot generate <posting> --template backend --lang en`, `copilot approve <cv_id>`, `copilot log-application <cv_id> --channel <where>`.
  - `ingest-facts` reads a hand-written TOML file with the contact details, the paths of the base CVs (Markdown), the facts with their variants, and the headlines and summaries, which name their facts by key. `data/sample/profile.toml` documents the format. The maintainer's own file goes in `private/`.
  - It shows what is new or changed and saves it, as verified, only after the maintainer confirms. If the answer is no, nothing is saved.
  - Each fact has a `key` that never changes, and its ID is derived from it. Running the import again therefore updates edited facts and does not duplicate the rest. The same fact under another key is rejected.
  - Facts that are not in the file are left alone, so a small file is the way to add a course or certificate in M0. A variant that is removed from its fact stays stored, because CV lines may cite it, but loses its approval. A headline or summary that is not in the file is left alone, like a fact.
  - `analyze` reads the posting from a link, from a text file, or from standard input with `-`, stores it with its requirements and shows its ID. The same text is not sent to the model twice unless the maintainer asks with `--again`, which stores a new analysis.
  - `generate` takes the ID of an analyzed posting, its link or a text file, and analyzes a link or a file first if it is new. It shows the coverage, the lines that differ from their approved text, the dropped lines, the facts without an approved variant and what was left out.
  - It stores the CV as a draft and writes the PDF and the Markdown to `private/cvs`, or to the folder given with `--output`. If no experience line passes the checks, it stores nothing.
  - `--lang` defaults to `en`. `--role` chooses the headline, the summary and the phrasing of the facts, and by default the title of the posting does.
  - `approve` checks the draft again, shows its diff against the base CV and the lines that a model rewrote, and asks. If a fact, a text or a contact detail has changed since the CV was generated, it refuses and asks for a new one. It also makes sure that the PDF in the folder is the one of the approved lines.
  - `log-application` is a basic record: posting, approved CV version, date, channel, status and notes. It only takes an approved CV that was not sent before. The date is today unless `--date` says otherwise, and never in the future.
- **CLI (M1):** `copilot list-applications`, `copilot update-application <application_id> --status <status> --notes <text>`.
  - `list-applications` shows every application, the newest first, with its status, notes and ID. `--status` shows only one status, and can be repeated.
  - `golden-export <posting> --name <name>` writes a golden case (section 9) from a posting that has a CV, and `golden-score` scores the selection against the cases. Neither calls a model.
  - `copilot spend` adds up the model calls of the spend ledger (section 11) by day, command and model.
  - `verify-fact <fact_id>` shows a proposed fact, its evidence and the line that a CV would show, and asks. If the answer is yes, the rules run on the line, the fact is verified and the line approved, and the command prints the entry to paste into the profile file. `--discard` deletes a proposal instead; a verified fact cannot be deleted this way. Without an ID, it lists the proposals. See [ADR 0021](adr/0021-proposed-credentials-wait-for-the-maintainer.md).
  - `update-application` changes the status, the notes or both, and shows the old values. New notes replace the stored ones. It never changes the CV, the posting, the date or the channel, because they say what was sent.
- **MCP server (M1):** `copilot mcp` serves it over standard input and output. Its tools run the same code as the CLI, with the same checks. The server does not trust the model: every tool takes IDs and short texts, loads everything else itself and returns only declared fields. See [ADR 0014](adr/0014-mcp-tools-never-approve.md).
  - `search_facts`, `analyze_posting`, `coverage_report`, `generate_cv` and `validate_cv`, plus `record_application`, `list_applications` and `update_application`.
  - `analyze_posting` takes the text of a posting or its link, one of the two.
  - There is no tool that approves. Only the maintainer approves a CV, in a terminal (rule 6).
  - `coverage_report` returns the stored coverage of a posting, and asks the model only when there is none or when the client asks to refresh it.
  - `generate_cv` can take longer than a client waits for a call. After 40 seconds it answers that the CV is still running, and the same call again picks it up without starting another one.
  - `validate_cv` runs rules 1 to 4 and 7 on a stored CV, as `approve` does, and can try another text for some of its lines. It stores nothing and does not call the judge.
  - No tool returns contact details or evidence, including a copy of one written inside a fact, a posting or a note.
  - `add_credential` (M1) records a course or certification from any MCP client. It stays unverified until the maintainer runs `copilot verify-fact <fact_id>` (also M1): a model can propose a fact, but only the maintainer can make it usable.
    - The line that a CV shows is built from the title and the organization, so no model words it. A course that is not finished says so in it.
    - The same proposal twice is stored once. A proposal that clashes with another one, or with a verified credential of the same dates, is refused. A renewal with other dates is a new fact.
  - `copilot mcp --http` serves the same tools over HTTP, for the demo. It does not start without a key of at least 32 characters in `COPILOT_MCP_KEY`, and every request needs it as a bearer token. Only the health check is open. `generate_cv` answers `running` after 20 seconds, and with a demo bucket it returns links to the files instead of paths.
  - `gap_radar` comes with the gap radar, in M5.
- **Web:** a React site in English with two ways in, plus the FastAPI endpoints behind the second. See [ADR 0027](adr/0027-the-site-is-react-built-with-vite.md).
  - **Open demo (M3), no account.** The landing page explains the project and shows finished examples: for each profile and a few sample postings, the coverage report, the CV with the facts behind each line, the lines that were rejected and why, and the PDF. Each one is the output of a real run of the pipeline, made once, saved as it came out and replayed as a simulation: nothing in it is edited or written by hand, and the page says that it is a recorded run. See [ADR 0026](adr/0026-the-open-demo-replays-recorded-runs.md). The visitor picks one; nothing is typed, no model is called and nothing is stored.
  - **With an account (M4).** The visitor signs in with Google or GitHub, picks a profile, pastes the text of a posting and gets the same result, made for that posting. They see their own results of the last 30 days, can delete them, and can delete their account.
  - Up to five fictional profiles. It starts with three: senior backend engineer, junior full stack developer, and AI engineer. Product manager and human resources follow once the roles, headlines, skill groups and evals cover work that is not engineering.
  - A posting that has little to do with the profile shows many gaps. The page says so and does not hide it.
  - Neither way approves a CV, logs an application or reads a link: only pasted text. No CV or profile of a visitor is accepted.
  - A CV is generated inside one request of at most 5 minutes, and its state is stored in the database, not in the memory of the server.
- **Trying it with one's own CV (M5, optional):** not designed. It adds to the accounts of M4, and before any code it needs its own ADR and a new review of the privacy notice. At least: facts that belong to one account and that no other can read, contact details removed before any model call, facts that the person confirms one by one, temporary data deleted within a day unless they ask to keep it, and limits per account.
- **Local web UI (M5, optional):** the diff, approvals and an applications dashboard for the maintainer's own use, on their machine.

## 9. Evaluation

- **Sample set (M0):** a small set of fictional postings with expected requirements, facts and lines, run by CI as soon as posting analysis exists. It contains no real data.
- **Posting analysis (M0):** `uv run python -m evals` reports the F1 of the requirements, of their technologies, of must against nice and of the posting details. It fails if the model returns anything that the posting does not say, even though the code discards it.
- **Tailoring (M0):** the same command checks a few labeled requirements against projects, and fails if a project passes for work experience. It reports the facts that show a requirement and that the answer did not name. It measures the judge against hand-labeled lines, headlines and summaries included, and fails if it accepts an unsupported one.
- **Whole CVs (M0):** the same command generates a CV for every posting of the sample set, one more in Spanish, and one as if every character that is cut saved a page. The fictional CVs fit in one page, so that last one is where the drafting model runs. It fails on any unsupported claim, and on any requirement whose coverage is above its label. The claims are looked for without trusting the pipeline: the deterministic rules run again on the final lines, the judge reads each rewritten line again by itself, and the names that the posting asks for and no fact shows must not be in the CV. It reports the coverage accuracy and the expected facts that a CV does not use.
- **Golden cases (M1):** real postings turned into cases: the posting, its requirements with the coverage that the model gave, and the work and project facts that the maintainer wants in the CV. Because the coverage is kept, scoring the selection calls no model. It reports precision (how many chosen facts were wanted) and recall (how many wanted facts were chosen). The real cases stay in `private/golden`. The public ones in `evals/golden`, run with `uv run python -m evals.golden`, are rewritten over a fictional profile. See [ADR 0018](adr/0018-golden-cases-keep-their-coverage.md).
- **Metrics:** unsupported claims (must be 0), requirement extraction F1, coverage accuracy, fact selection precision@k against the golden cases, judge agreement with human labels, and ATS readability checks (text extractable from the PDF, standard headings, and a single column except in the two visual designs of [ADR 0028](adr/0028-five-designs-and-fixed-palettes.md)).
- **When they run:** by hand, because they call the real model ([ADR 0012](adr/0012-run-the-evals-by-hand.md)). The maintainer starts the Evals workflow on a branch when a change can alter a decision of the pipeline: prompts, models, selection, retrieval, validators or the judge. They fail on any unsupported claim from M0. From M2 they also fail on a metric drop beyond its threshold.
- **CI:** a merge to `main` requires both checks, `checks` and `evals`. The second one never calls the model: it warns when a pull request changes something that the evals measure.

## 10. Privacy

- Real personal data is stored only on the maintainer's machine: the local database and a `private/` folder listed in `.gitignore`, which also holds the base CVs.
- **Accepted exception:** analyzing postings, drafting and judging send the posting text and the relevant facts, variants and draft lines to the Anthropic API. The maintainer accepts this. By default, Anthropic deletes API inputs and outputs [within 30 days](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data), with exceptions such as content flagged for policy violations, and [does not train on them](https://platform.claude.com/docs/en/build-with-claude/api-and-data-retention) without permission.
- **Accepted exception for MCP (M1):** what a tool returns (facts, requirements, coverage, CV lines and applications) enters the conversation of the MCP client, and with a hosted client such as Claude it leaves the machine. The maintainer accepts this. Contact details and evidence are never returned, and the PDF and the Markdown, which have the contact details, are only named by their path.
- LangGraph can send its state to LangSmith. The pipeline turns that off, whatever the environment says.
- Evidence (links and documents) is not part of any prompt.
- The `profile` table (name, email, phone, location, links) is never sent to the API. The template adds it when rendering.
- Embeddings are computed locally, so indexing and searching facts sends nothing to a third party.
- The repository ships a fictional profile and fictional postings for demos, tests and evals.
- PDFs with real data are never committed. The demo environments use only fictional profiles.

The open demo (M3) takes no input and stores nothing. The demo with accounts (M4) is the one place where data of other people arrives:

- **Account:** the name, the email and the picture address that Google or GitHub return, and the sessions. There are no passwords, and no token of Google or GitHub is stored. The data is kept in the database of the demo and is never part of a prompt.
- **Input:** the text of a posting. A short notice next to the field says not to paste personal data, and that the text is sent to Anthropic and Cloudflare.
- **Privacy notice:** published before the first account can be created, and accepted when signing up. It names who is responsible and their address, the data, the purposes, who receives it (Neon, Vercel, Anthropic, Cloudflare, Google or GitHub), for how long it is kept and what happens to it afterwards (hidden data is not called deleted), how to exercise the rights of access, correction, cancellation and objection (ARCO), and how changes are announced. Mexico's data protection law (LFPDPPP) applies, and a lawyer reviews the notice before the accounts open.
- **Soft deletion:** postings and accounts have a `deleted_at` date, and what has one is no longer shown or used; the rows are kept, except as said below. A posting and everything made from it get it 30 days after it arrives, or earlier when the person deletes it. An account that is not used for 12 months gets it too. A hidden CV still counts for the limits. Logs hold no text of a posting and no email.
- **Permanent deletion:** when a person deletes their account or asks for their data to be deleted, their account, sessions and postings, with everything made from them, are erased for good in every database, hidden rows included. Copies in the provider's database backups go away when its restore window ends. If the lawyer finds that the law requires a blocking period first ([articles 10 and 24 of the LFPDPPP](https://www.diputados.gob.mx/LeyesBiblio/pdf/LFPDPPP.pdf): the data is kept unused, only to answer for liabilities, and then erased), its length is set then. The notice describes what really happens.
- **Isolation:** one account never reads what another pasted or generated.
- [Cloudflare does not train on the content sent to Workers AI](https://developers.cloudflare.com/workers-ai/platform/privacy/) and does not keep it once the request is answered. Anthropic's retention is the one above.
- Real data of the maintainer never reaches a deployed environment.

## 11. Infrastructure

- **Local:** Docker Compose with PostgreSQL 16 and pgvector. Typst and the embedding model run inside the Python process.
- **Site (M3):** React and Vite, as static files on Vercel (Hobby). The examples of the open demo are files of the site, so it needs no server and no database.
- **Demo with accounts (M4):** the FastAPI application on Vercel, which also serves the site, PostgreSQL with pgvector on Neon (free) with one database for each fictional profile and one for accounts and limits, our own sign-in with Google and GitHub, and embeddings from Cloudflare Workers AI. It is always reachable, with nothing to turn on. See [ADR 0022](adr/0022-one-database-per-demo-profile.md), [ADR 0023](adr/0023-public-demo-on-vercel-and-neon.md), [ADR 0024](adr/0024-hosted-embeddings-when-deployed.md) and [ADR 0025](adr/0025-our-own-sign-in-with-google-and-github.md). If a CV does not fit the limits of a Vercel function, the API moves to Cloud Run.
  - Limits: 3 CVs for each account and 20 for everybody per day, and a key of the Anthropic API used only by the demo, with a spend limit of US$5 a month (about 100 CVs in quality mode, an estimate from [`docs/costs.md`](costs.md)). When a limit is reached, the page says so.
- **AWS environment (M4):** AWS with Terraform, in `infra/`, described since M1 and not applied yet. It is applied once, for a few hours, to show that the same code runs there; the evidence (diagram, recording, measured cost) is kept and the environment destroyed. No document says that it was deployed before that. See [ADR 0020](adr/0020-demo-on-fargate-and-aurora.md).
- **CI/CD:** GitHub Actions with OIDC to AWS; no long-lived keys.
- **Spend ledger (M1):** each model call of the CLI, of the MCP server and of the evals is appended to `private/spend.jsonl`, run from the repository folder: date, command, model, tokens and cost at the price of that day. It holds no text of a posting, a fact or a CV. [`docs/costs.md`](costs.md) compares the models with measured numbers.
- **Observability (M2):** OpenTelemetry traces per posting, with tokens, cost and latency for each LLM call, following the GenAI semantic conventions.

## 12. Tech stack

- Python 3.12+, uv, FastAPI, the official MCP Python SDK, LangGraph, Anthropic API (Claude), Pydantic v2, Typer.
- Models: Claude Haiku 5.5, and Claude Sonnet 5.6 for coverage and the judge. A step moves to the larger one only if it does not pass the evals ([ADR 0011](adr/0011-use-the-smallest-model-that-passes.md)). `COPILOT_MODELS=economy` runs coverage and the judge on Haiku too, with more effort and rules of its own; `quality` is the default ([ADR 0015](adr/0015-an-economy-mode-for-the-review-steps.md)).
- SQLAlchemy 2 with Alembic migrations, psycopg 3, pgvector; FastEmbed for local embeddings ([ADR 0001](adr/0001-local-embeddings.md)).
- Typst for PDF rendering, through the `typst` Python package pinned in `uv.lock`.
- React, Vite and TypeScript for the landing page and the demos (M3); Authlib for sign-in (M4).
- pytest, ruff, mypy; Terraform; GitHub Actions.
- Optional: SQS or Kafka for the gap radar.

## 13. Repository layout

```text
cv-copilot/
  src/copilot/
    cli.py
    domain.py       # types shared by every module; no database or model access
    llm.py          # calls to the Anthropic API with typed answers
    facts/          # profile file, import and approval of variants, headlines and summaries
    mcp/            # MCP server and tools
    demo/           # what only the demos use: seed, file links and limits
    pipeline/       # posting analysis, LangGraph graph and nodes
    applications/   # diff against the base CV, approval and application log
    retrieval/      # full-text search, pgvector and RRF
    validation/     # deterministic validators and LLM judge
    render/         # Markdown and PDF, with one Typst template per role
    db/             # SQLAlchemy models and Alembic migrations
    api/            # FastAPI (M4)
  web/              # React landing page and demos (M3 and M4)
  data/sample/      # fictional profile, base CV and postings
  private/          # real data and base CVs (git-ignored)
  evals/            # runner, scoring and expected results
  infra/            # Terraform
  docs/
    spec.md
    adr/
  tests/
```

## 14. Milestones and acceptance criteria

| Milestone | Scope | Acceptance criteria |
| --- | --- | --- |
| M0 — Facts and CLI | Schema and migrations, fictional profile, import of the maintainer's real CVs into the local fact base, CLI that turns a pasted posting into a validated PDF, basic application log, sample-set evals in CI | A real posting produces a validated PDF; zero unsupported claims on the sample set |
| M1 — MCP and evals | MCP server tools, including the application log and adding courses and certifications; postings by URL; golden cases; the AWS environment described with Terraform | An application is generated and recorded from an MCP client; evals pass when run by hand |
| M2 — Quality gates and observability | CI blocks eval regressions; OpenTelemetry traces with cost per posting | A deliberate prompt regression fails CI; traces show tokens, cost and latency per posting |
| M3 — Landing and open demo | Landing page, finished examples over the fictional profiles, deployment of the site | Anybody, with no account, picks an example and sees the coverage, the CV with the facts behind each line, the rejected lines and the PDF; zero unsupported claims; nothing typed and nothing stored |
| M4 — Accounts and live demo | Sign-in, FastAPI, profiles and pasted postings, limits, privacy notice, soft and account deletion, deployment, AWS evidence | A visitor signs in, picks a profile, pastes a posting and downloads a CV with zero unsupported claims; one account cannot read another's data; the limits hold; the notice was reviewed and says what really happens to the data; a deleted result is no longer shown; deleting the account erases the person's data for good; the AWS environment was applied once, recorded and destroyed |
| M5 — Extensions (optional) | Trying it with one's own CV, local diff and approval UI, applications dashboard, gap radar across postings, OAuth for the MCP server | Set when each one is designed |

M3 is built before M2, because it does not depend on it. The cards of a milestone are in `docs/tasks/`.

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
- **Public demo abuse:** the demo with accounts spends real money on every CV, and one person can open several accounts. Limits per account and per day, and the spend limit of its own key, bound it. A pasted posting can carry instructions; the checks of section 7 still apply to every line.
- **Data of other people:** accounts make the maintainer responsible for names and emails, and the privacy notice has to show their name and an address.
- **Own sign-in:** a mistake in it exposes accounts. A maintained library, the rules of [ADR 0025](adr/0025-our-own-sign-in-with-google-and-github.md) and their tests bound that.
- **Free plans:** Vercel, Neon and Cloudflare can change their limits. The API stays a normal FastAPI application and PostgreSQL, so it can move.
- **Open questions:** whether a CV fits in one Vercel request (measure first in M4); whether hosted embeddings find the same facts as local ones; whether a model should draft the profile file from a base CV, which would need the contact details removed first (in M0 the maintainer writes it by hand); cover letters and recruiter messages (post-MVP).

## 17. Demo plan

A two-minute video: paste a posting → coverage report → generated CV with line-to-fact links → the validator rejecting an invented number → approved PDF and logged application. It uses the CLI and the MCP server, where approval happens. From M3 the public site shows the same up to the PDF.
