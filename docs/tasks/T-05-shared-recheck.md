# T-05: Share the second check of a finished CV

Branch: `refactor/m3-shared-recheck`
Needs: pull request #34 merged
Covers: M3, "zero unsupported claims". ADR 0026, "Unsupported claims stop an example twice"

## Goal

The evals check a finished CV again without trusting the pipeline. Recording an example needs the same
check, and `src/` cannot import `evals/`, so the two functions move to `src/`. Nothing changes in what
they do.

## Read first

- `evals/sample_set.py`: `broken_rules`, `rewrites` and `rejected_rewrites`
- `tests/evals/test_sample_set.py`
- `src/copilot/pipeline/generation.py`: `GeneratedCV` and `generate_cv`

## Change

- Create `src/copilot/pipeline/recheck.py` with the three functions, moved with their comments:

  ```python
  def broken_rules(given: TailoringInput, result: TailoringResult) -> Iterator[str]
  def rewrites(result: TailoringResult) -> tuple[LineProgress, ...]
  def rejected_rewrites(client: Anthropic, given: TailoringInput, result: TailoringResult) -> Iterator[str]
  ```

- `evals/sample_set.py` imports them, and keeps no copy.
- `src/copilot/pipeline/generation.py`: `GeneratedCV` gets the field `given: TailoringInput`, which `generate_cv` already builds.
- Create `tests/pipeline/test_recheck.py` with the new test. The ones of `tests/evals/test_sample_set.py` stay there: they use its helpers, and now they run the functions that it imports.

## New dependencies

None.

## Done when

- [ ] `grep -rn "def broken_rules\|def rejected_rewrites" src evals` finds each one once, in `recheck.py`
- [ ] The tests that exist pass with their expected values unchanged
- [ ] New test in `test_recheck.py`, with `FITS` and `model` of `tests/pipeline/test_graph.py`: the judge rejects `APPROVED` with "Unclear.", the draft is "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day.", and the judge accepts it the first time and rejects it the second with "Changed." → `broken_rules` gives `[]`, and `rejected_rewrites` gives `["meaning: Changed.: Designed an event pipeline on Amazon SQS that processes 400,000 messages a day."]`
- [ ] The full check passes

## Not in this task

`_broken_rules` of `graph.py`, which is another function, and any change of a rule. The `evals` check
warns because `src/copilot/pipeline` changes. The behavior does not, so it needs no run: say it in the
pull request.

## For the owner

Nothing.

## Report (executor)

_What changed, output summary of the check, doubts, anything left out._
