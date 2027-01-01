# T-13: Record the remaining examples

Branch: `feat/m3-remaining-recordings`
Needs: T-07 merged
Covers: section 8, "for each profile and a few sample postings". M3, "zero unsupported claims"

## Goal

Two examples for each of the three profiles, one of them with a posting that fits badly.

## Read first

- `docs/tasks/T-07-first-recordings.md`, with its report
- `tests/demo/test_recorded_examples.py`

## Change

The owner records first, and commits the files:

| Profile | Posting | Role | Fit |
| --- | --- | --- | --- |
| `senior-backend` | `backend-engineer.md` | backend | Recorded in T-07 |
| `senior-backend` | `platform-engineer.md` | cloud | Partial. Optional, not recorded |
| `senior-backend` | `ai-engineer.md` | ai | Bad |
| `junior-full-stack` | `full-stack-engineer.txt` | full_stack | Partial: it asks for a Staff level |
| `junior-full-stack` | `backend-engineer.md` | backend | Partial. Optional, not recorded |
| `junior-full-stack` | `data-engineer.es.md` | software | Bad. The posting is in Spanish and the CV in English |
| `ai-engineer` | `ai-engineer.md` | ai | Recorded in T-07 |
| `ai-engineer` | `data-engineer.es.md` | software | Good. Optional, not recorded |
| `ai-engineer` | `full-stack-engineer.txt` | full_stack | Bad |

The fit is what we expect, not a result to reach. Every role has a headline and a summary in its profile.
Then the executor changes the minimum of files in `test_recorded_examples.py` from 2 to 6, and writes the
costs in `docs/costs.md`.

The owner lowered the number from nine to six on 2027-01-01. The other three are optional.

## New dependencies

None.

## Done when

- [x] Six JSON files and six PDFs, exactly as the command wrote them, and the `role` of each is the one of the table
- [x] `test_recorded_examples.py` finds 0 rejections in all of them
- [x] The evals and all the recordings of M3 add up to less than US$2 in `copilot spend`
- [x] The full check passes

## Not in this task

Recording an example again to get another result, and any change of a prompt or a profile.

## For the owner

Before: record the four that are missing, with the commands of T-07 and one database for each profile.
After: read each PDF against its profile.

## Report (executor)

| Example | Cost | Seconds | Pages | Covered, partial, gap | Rejected texts | Dropped lines |
| --- | --- | --- | --- | --- | --- | --- |
| `senior-backend--ai-engineer` | US$0.058 | 27 | 1 | 3, 3, 2 | 2 | 1 |
| `junior-full-stack--full-stack-engineer` | US$0.030 | 22 | 1 | 2, 2, 1 | 0 | 0 |
| `junior-full-stack--data-engineer.es` | US$0.028 | 15 | 1 | 1, 1, 4 | 0 | 0 |
| `ai-engineer--full-stack-engineer` | US$0.061 | 35 | 2 | 1, 1, 3 | 0 | 0 |

- **One example was recorded twice, and the owner approved it.** In the first run of `ai-engineer--full-stack-engineer` (US$0.068, 62 seconds) the rule `meaning` dropped the summary, because the text in the profile said "APIs" and "assistants" where the facts have one of each. That text was corrected in `data/sample/ai-engineer.toml`, the first run was discarded, and the second one used a new database. `ai-engineer--ai-engineer` does not use that text, so it is still right.
- `senior-backend--ai-engineer` is as it came out, without a summary: the one in the profile says "an assistant" and the fact says "search". It shows that the pipeline prefers to drop a line. It is the only example with a dropped line.
- The evals and all the recordings of M3 add up to US$0.87.
- The owner asked the coordinator to run the commands. The coordinator compared the lines of every CV with its profile and found no claim that it does not make.
- Full check with the database: 809 tests passed and 23 were skipped, which need the real embedding model. Lint, formatting, types and the four commands of the site pass.
- Another session of the local model reviewed the costs, the card and the summaries. It reported one claim, Python and PostgreSQL in a summary, because its message did not have the technologies of the facts. Both facts have them, so it is not a defect.
