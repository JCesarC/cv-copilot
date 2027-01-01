# T-04: Add the AI engineer profile

Branch: `feat/m3-ai-profile`
Needs: T-03 merged
Covers: section 8, "It starts with three: [...] data or AI engineer". M3, "the rejected lines"

## Goal

A third fictional person, with a career long enough to need more than one page. Then the pipeline has
to shorten lines, which is when a model writes and the checks can reject a draft.

## Read first

- `data/sample/profile.toml`: the format and the comments at its start
- `src/copilot/demo/profiles.py`
- `src/copilot/pipeline/selection.py`: `MAX_LINES_PER_JOB`, `MAX_PROJECTS`, `MAX_LINES_PER_PROJECT`
- `tests/pipeline/fake_model.py`
- `evals/sample.py`: `load_sample_profile`, `tailoring_input`

## Change

- Create `data/sample/ai-engineer.toml`, all in English, with no `base_cvs`. The contact is "Noor Example", `noor@example.com`, "Shelbyville (remote)", with no phone and no links.
- Add `AI_ENGINEER = "ai-engineer"` to `DemoProfile` and its file to `PROFILE_FILES`.
- Facts, each with one variant of 20 to 35 words, of angle `ai` or `any`:

  | Group | Facts | Subjects, with a metric in at least 3 of each job |
  | --- | --- | --- |
  | Example Assist, "Senior AI Engineer", from 2023-04, current | 5 | hybrid search with pgvector, evals that block a release, an agent with LangGraph, cost per answer, on-call |
  | Sample Insights, "Machine Learning Engineer", 2020-02 to 2023-03 | 5 | a ranking model, a feature pipeline with Airflow, model monitoring, an API with FastAPI, a data warehouse on BigQuery |
  | Example Freight, "Data Engineer", 2017-06 to 2020-01 | 5 | nightly pipelines, SQL tuning on PostgreSQL, data quality checks, a migration to AWS, reports |
  | "Paper Finder", project, start and end 2024 | 3 | its search, its evaluation, its users |
  | "Eval Kit", project, start and end 2025 | 3 | its scoring, its command line, its adoption |
  | Education, one certification, one course | 3 | |
  | English and Spanish | 2 | |

- Headline and summary for `ai` ("AI Engineer"), `software` ("Software Engineer") and `full_stack` ("Software Engineer"). They follow the rules of T-03.
- `tests/demo/test_profiles.py`, from T-03, already covers every profile. Add the case of the drafts there.

## New dependencies

None.

## Done when

- [x] `load_profile_file` accepts the file: 26 facts, 3 headlines, 3 summaries
- [x] `check_variant` and `check_role_text` reject none of its texts, without a database
- [x] With the posting `ai-engineer.md` and `FakeModel(support={r.text: ("",) for r in case.requirements})`, where every fact supports everything, `tailor` asks for drafts: `"draft"` is in the names of `fake.calls`. The same test with `data/sample/profile.toml` gives `["coverage", "judge"]`, as today
- [x] The approved texts of that CV take 2 pages. A trial with 15 job facts and 6 project facts of 20 to 35 words gave 2 pages and 22 lines
- [x] Seeding `ai-engineer` leaves "Noor Example" and no text without approval
- [x] The full check passes

## Not in this task

`data/sample/profile.toml`, `evals/` and the limits of the selection. Do not write a text so that a
check rejects it: the profile has to be good, and only long. As in T-03, the change needs no evals.

## For the owner

Read every text of the file. The seed approves them without asking, so your review is the approval.

## Report (executor)

- `data/sample/ai-engineer.toml` (new): 26 facts, 3 headlines and 3 summaries, all invented and in English. `DemoProfile` has the member `ai-engineer`.
- With every fact in the selection, its CV takes 2 pages and the pipeline asks for drafts. The one of `data/sample/profile.toml` still takes 1 page and asks for none.
- Full check with the database: lint, formatting, types and the four commands of the site pass; 797 tests passed and 23 were skipped, which need the real embedding model.
- The local model wrote the facts and the tests, in six short tasks. The coordinator wrote the headlines, the summaries, the credentials and languages, and the final text of two facts.
- Another session of the local model reviewed every text, with no real defects. The coordinator reviewed the code and the tests.
- Left for the owner: reading every text of the file.
