# T-13: Record the remaining examples

Branch: `feat/m3-remaining-recordings`
Needs: T-07 merged
Covers: section 8, "for each profile and a few sample postings". M3, "zero unsupported claims"

## Goal

Three examples for each of the three profiles, one of them with a posting that fits badly.

## Read first

- `docs/tasks/T-07-first-recordings.md`, with its report
- `tests/demo/test_recorded_examples.py`

## Change

The owner records first, and commits the files:

| Profile | Posting | Role | Fit |
| --- | --- | --- | --- |
| `senior-backend` | `backend-engineer.md` | backend | Recorded in T-07 |
| `senior-backend` | `platform-engineer.md` | cloud | Partial |
| `senior-backend` | `ai-engineer.md` | ai | Bad |
| `junior-full-stack` | `full-stack-engineer.txt` | full_stack | Partial: it asks for a Staff level |
| `junior-full-stack` | `backend-engineer.md` | backend | Partial |
| `junior-full-stack` | `data-engineer.es.md` | software | Bad. The posting is in Spanish and the CV in English |
| `ai-engineer` | `ai-engineer.md` | ai | Recorded in T-07 |
| `ai-engineer` | `data-engineer.es.md` | software | Good |
| `ai-engineer` | `full-stack-engineer.txt` | full_stack | Bad |

The fit is what we expect, not a result to reach. Every role has a headline and a summary in its profile.
Then the executor changes the minimum of files in `test_recorded_examples.py` from 2 to 9, and writes the
costs in `docs/costs.md`.

The coordinator completes this card after T-07: its cost and its time can lower the number of examples.

## New dependencies

None.

## Done when

- [ ] Nine JSON files and nine PDFs, exactly as the command wrote them, and the `role` of each is the one of the table
- [ ] `test_recorded_examples.py` finds 0 rejections in all of them
- [ ] The evals and all the recordings of M3 add up to less than US$2 in `copilot spend`
- [ ] The full check passes

## Not in this task

Recording an example again to get another result, and any change of a prompt or a profile.

## For the owner

Before: record the seven that are missing, with the commands of T-07 and one database for each profile.
After: read each PDF against its profile.

## Report (executor)

_For each run: cost, seconds, pages, rejected texts and dropped lines. Doubts, anything left out._
