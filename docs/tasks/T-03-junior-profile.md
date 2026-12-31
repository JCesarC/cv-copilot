# T-03: Add the junior full stack profile

Branch: `feat/m3-junior-profile`
Needs: T-02 merged
Covers: section 8, "It starts with three: [...] junior full stack developer"

## Goal

A second fictional person, early in their career, whose CV is short and does not hide it.

## Read first

- `data/sample/profile.toml`: the format and the comments at its start
- `src/copilot/demo/profiles.py`
- `tests/integration/test_demo.py`
- `docs/spec.md`, section 7

## Change

- Create `data/sample/junior-full-stack.toml`, all in English, with no `base_cvs`. The contact is "Sam Example", `sam@example.com`, "Springfield", with no phone and no links.
- Add `JUNIOR_FULL_STACK = "junior-full-stack"` to `DemoProfile` and its file to `PROFILE_FILES`.
- Facts, each with one variant of angle `full_stack` or `any`:

  | Key | Kind | Where and when | What it has to say |
  | --- | --- | --- | --- |
  | `studio-booking-form` | achievement | Example Studio, "Junior Full Stack Developer", from 2025-06, current | Rebuilt the booking form with React and TypeScript. Abandoned bookings went from 30% to 18% |
  | `studio-api` | responsibility | the same job | Maintains 6 REST endpoints in Node.js on PostgreSQL |
  | `studio-tests` | achievement | the same job | Added 45 automated tests with Playwright |
  | `library-intern-search` | achievement | Example City Library, "Web Development Intern", 2025-01 to 2025-05 | Built the search page of a catalog of 12,000 books with React |
  | `library-intern-accessibility` | responsibility | the same job | Fixed 20 accessibility problems |
  | `project-recipe-box` | project | "Recipe Box", start and end 2024 | A recipe application with Next.js and PostgreSQL |
  | `project-bus-times` | project | "Bus Times", start and end 2023 | A page with the next buses of 8 stops, in JavaScript |
  | `degree-software` | education | Example State University, "BSc in Software Engineering", 2021 to 2025 | The degree |
  | `language-english`, `language-spanish` | spoken_language | | Fluent, native |

- Headline and summary for `full_stack` ("Full Stack Developer"), `software` ("Software Developer") and `backend` ("Backend Developer"). The summary of each role is one or two sentences, cites its facts, and names no level and no years of experience.
- Create `tests/demo/test_profiles.py`, with the checks below for every member of `DemoProfile`.

## New dependencies

None.

## Done when

- [x] `load_profile_file` accepts the file: 10 facts, 3 headlines, 3 summaries
- [x] `check_variant` and `check_role_text` reject none of its texts, without a database
- [x] No two profiles have the same email: the seed uses it to know whose database it is
- [x] Seeding `junior-full-stack` leaves "Sam Example" and no text without approval
- [x] Seeding it in a database that has `senior-backend` raises `SeedRefused` and writes nothing
- [x] The full check passes

## Not in this task

`data/sample/profile.toml` and `evals/`: the labels of the evals depend on them. The `evals` check
warns about any change in `data/sample`. This one needs no run, because the evals do not read this
file: say it in the pull request.

## For the owner

Read every text of the file. The seed approves them without asking, so your review is the approval.

## Report (executor)

- `junior-full-stack.toml` has "Sam Example": 10 facts, 3 headlines and 3 summaries. `DemoProfile` has the new member.
- `test_profiles.py` checks the texts of every profile without a database. Two new tests of the seed need it.
- Full check with the database: lint, formatting and types pass; 792 tests passed and 23 were skipped, which need the real embedding model.
- The evals were not run: they do not read this file.
- The coordinator wrote the texts, and the local model the file and the tests. The coordinator corrected the comment at the start of the file, which was wrong.
- Reviewed by the coordinator and by a second session of the local model, with no defects.
