# T-02: Seed the demo with a profile chosen by name

Branch: `feat/m3-seed-by-profile`
Needs: pull request #34 merged
Covers: M3, "finished examples over the fictional profiles". ADR 0022, "seeded from one profile file each"

## Goal

The seed loads one profile of a fixed list. Without a name it loads the one of today, because the
container of the AWS environment starts it that way.

## Read first

- `src/copilot/demo/seed.py`
- `tests/integration/test_demo.py`
- `infra/entrypoint.sh`
- `docs/adr/0022-one-database-per-demo-profile.md`

## Change

- Create `src/copilot/demo/profiles.py`:

  ```python
  class DemoProfile(StrEnum):
      SENIOR_BACKEND = "senior-backend"


  PROFILE_FILES: dict[DemoProfile, Path]  # SENIOR_BACKEND: data/sample/profile.toml
  ```

- `src/copilot/demo/seed.py`: `seed(session, *, now, profile=DemoProfile.SENIOR_BACKEND)`, and
  `require_only(session, file)` in place of `_require_only_sample`, because T-06 uses it. `main` reads
  an optional name from the command line. Any other name ends with exit code 2 and the list of names.
- `tests/demo/test_seed.py` (new): the cases that need no database. `tests/integration/test_demo.py`: the one
  that names the profile.

## New dependencies

None.

## Done when

- [ ] `python -m copilot.demo.seed` and `python -m copilot.demo.seed senior-backend` load "Ada Example"
- [ ] `python -m copilot.demo.seed other` → exit code 2, the message contains "senior-backend", and it does not connect to the database
- [ ] `set(PROFILE_FILES) == set(DemoProfile)`, and every file exists
- [ ] The tests that exist in `test_demo.py` pass with their expected values unchanged
- [ ] The full check passes

## Not in this task

New profiles, and `infra/`. The seed still takes no path: it approves texts without asking, so it only
accepts files that were reviewed in a pull request.

## For the owner

Nothing.

## Report (executor)

_What changed, output summary of the check, doubts, anything left out._
