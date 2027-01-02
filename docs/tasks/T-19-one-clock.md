# T-19: Date a CV with the clock of the computer

Branch: `fix/m3-one-clock`
Needs: nothing
Covers: section 7, the check before approving a CV. The owner asked for it on 2027-01-01

## Goal

A CV is not refused, and the tests do not fail at random, because two clocks differ.

`check_cv` refuses a CV when a text that it uses was approved after the CV was created. `approved_at` comes from the clock of the computer and `created_at` from the clock of PostgreSQL. When the second one is late, a text approved just before the CV looks newer. Ten tests of `tests/integration/test_approve.py` failed for this reason in one run, and passed in the next.

## Read first

- `src/copilot/pipeline/generation.py`: `generate_cv` and `_store_cv`
- `src/copilot/applications/approval.py`: the comparison with `row.created_at`
- `tests/integration/test_demo_record.py`

## Change

- `_store_cv` gets `now: datetime` and stores it as `created_at`. `generate_cv` passes the `now` that it already receives, which is the time when the generation starts. So a text that is approved while the CV is being written still counts as newer.
- `tests/integration/test_demo_record.py`: a test that the stored CV has `created_at == NOW`. `NOW` is a fixed date, so it fails with the clock of the database.

## New dependencies

None. No migration: the column and its default do not change.

## Done when

- [x] The new test fails without the change and passes with it
- [x] `tests/integration/test_approve.py` passes without a change, three times in a row
- [x] The full check passes

## Not in this task

The other dates that the database sets. Nothing compares them with the clock of the computer.

## For the owner

Nothing.

## Report (executor)

- `created_at` of a CV is the time when its generation starts, from the clock of the computer. CVs that exist keep their date.
- Without the change, in a copy, the new test fails with the date of the database.
- Full check with the database: lint, formatting, types and the four commands of the site pass; 912 tests passed and 23 were skipped, which need the real embedding model. `test_approve.py` passed three more times in a row.
- The local model wrote the change and the test. Another session of it reviewed them and found no defects.
