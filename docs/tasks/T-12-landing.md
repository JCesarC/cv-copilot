# T-12: Write the landing page

Branch: `feat/m3-landing`
Needs: T-09 merged
Covers: M3, "Landing page" and "Anybody, with no account, picks an example". "Nothing typed and nothing stored"

## Goal

A visitor understands the project in one screen and picks a recorded example.

## Read first

- `docs/spec.md`, sections 1, 7 and 8 ("Open demo")
- `README.md`
- `web/src/pages/Home.tsx`, `web/src/App.test.tsx` and `web/src/examples.ts`

## Change

- `web/src/pages/Home.tsx`, in this order:
  1. The name, the positioning sentence that is already there, one more on what it does, and a link to the examples.
  2. How it works, in four steps: read the posting, find the facts, write and check each line, a person approves.
  3. What it never does: invent a claim, apply by itself, change the texts of the person.
  4. The examples, grouped by profile. Each card has the title and company of the posting, the counts of its coverage, and a link to its page.
  5. "These are recorded runs of fictional people. Nothing you do here is sent or stored."
  6. A link to the repository, https://github.com/JCesarC/cv-copilot.
- `web/src/profiles.ts`: `profileName(id: string): string`, with `senior-backend` "Senior backend engineer", `junior-full-stack` "Junior full stack developer" and `ai-engineer` "AI engineer". It throws for any other.
- `web/src/pages/Home.test.tsx`: the cases below.

## New dependencies

None.

## Done when

- [x] The page has exactly one link to `/examples/<id>` for each JSON of `web/content/examples/`
- [x] The counts of each card are the ones of its JSON
- [x] `profileName("other")` throws, and every example has a profile with a name
- [x] Neither the landing page nor any example page has `<form`, `<input` or `<textarea`
- [x] The page does not say that the project runs on AWS, or that a visitor can paste a posting: M4 is not built
- [x] The full check passes

## Not in this task

Sign-in, or a notice about M4.

## For the owner

Before: the repository has to be public for its link to work. If it is not, say it and the link waits.
After: read the text as somebody who does not know the project, and look at it on a phone.

## Report (executor)

- The landing page says what the project does, how it works and what it never does, and lists every recorded example under its profile.
- Full check with the database: lint, formatting, types and the four commands of the site pass; 809 tests passed and 23 were skipped, which need the real embedding model. The site tests also pass with the six examples of T-13.
- The coordinator looked at the page with six examples on a screen of a computer and one of a phone.
- The local model wrote the code and the tests, in two short tasks, with the text of the coordinator. Another session of it reviewed them and found one grammar error, which is corrected.
- The repository is public, so its link works.
