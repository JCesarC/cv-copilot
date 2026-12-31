# T-01: Define the recorded example

Branch: `feat/m3-recorded-example`
Needs: pull request #34 merged
Covers: M3, "sees the coverage, the CV with the facts behind each line, the rejected lines" (the data). ADR 0026

## Goal

A type that holds one finished run and is saved as JSON, and a function that builds it from the
result in memory without changing any text.

## Read first

- `docs/adr/0026-the-open-demo-replays-recorded-runs.md`
- `src/copilot/mcp/tools.py`, function `_generated`: the pattern to imitate
- `src/copilot/pipeline/graph.py`: `Failure`, `LineProgress`, `TailoringResult`
- `src/copilot/domain.py`
- `tests/pipeline/test_graph.py`: `model`, `rewrite`, `GIVEN` and `FITS`

## Change

Create `src/copilot/demo/example.py`. Every type extends `DomainModel`:

```python
class ExamplePosting:      title: str | None; company: str | None; text: str
class ExampleRequirement:  kind: RequirementKind; text: str; technologies: tuple[str, ...]
                           status: CoverageStatus; rationale: str; fact_ids: tuple[UUID, ...]
class ExampleFact:         id: UUID; kind: FactKind; summary: str
                           title: str | None; organization: str | None; period: str | None
class RejectedDraft:       text: str; rejections: tuple[Rejection, ...]
class ExampleLine:         section: Section; text: str; approved_text: str
                           fact_ids: tuple[UUID, ...]; variant_ids: tuple[UUID, ...]
                           rejected: tuple[RejectedDraft, ...]
class RunInfo:             recorded_at: datetime; commit: str; models: tuple[str, ...]
                           seconds: int  # how long the real run took
class Example:             schema_version: Literal[1] = 1
                           id: str; profile: str; role: Role; language: Language; run: RunInfo
                           posting: ExamplePosting; requirements: tuple[ExampleRequirement, ...]
                           lines: tuple[ExampleLine, ...]; dropped: tuple[ExampleLine, ...]
                           facts: tuple[ExampleFact, ...]

def build_example(
    result: TailoringResult, *, id: str, profile: str, posting: ExamplePosting,
    requirements: Sequence[PostingRequirement], facts: Sequence[Fact],
    role: Role, language: Language, run: RunInfo,
) -> Example
```

- `lines` are the accepted ones, in the order that the PDF prints them. It is the one of the result, except that in `experience` the current or latest job goes first, as `_entries` of `src/copilot/render/document.py` does. The lines of one job keep their order.
- `rejected` has every `Failure` of the line, in order. If `LineProgress.refused` is not empty, it ends with one more `RejectedDraft`: the approved text (`plan.source`) and those rejections. That text was tried again to replace a shorter one, and a check rejected it. It is nowhere else.
- `facts` has only the ones that a requirement or a line cites, once each, in the order of `facts`.
- `period` comes from `format_period`.
- `requirements` keeps the order that it receives, and joins the coverage by `requirement_id`.

Create `tests/demo/test_example.py`.

## New dependencies

None.

## Done when

All the tests use `backend-engineer.md`, the sample profile and the fake model of `test_graph.py`,
whose only supported requirement is "Experience with message queues such as SQS or RabbitMQ".

- [x] Coverage: 7 requirements in the order of the case. The one above is `covered` with 1 fact, whose summary starts with "Designed the event pipeline". The other 6 are `gap` with `fact_ids == ()`
- [x] With `GIVEN`, the drafts "Designed an event pipeline on Kafka." and then "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day." → the line has the second text, `approved_text` is `APPROVED`, and `rejected` has 1 entry with the first text and a reason that contains "Kafka"
- [x] With `GIVEN`, a judge that answers "Unclear." only to `APPROVED`, and the draft "Designed an event pipeline on Amazon SQS that processes 400,000 messages a day." → the line has the draft, `failures` is empty, and `rejected` has 1 entry: `APPROVED`, with the rule `meaning` and the reason "Unclear."
- [x] With `FITS`, where only "Comfortable owning a service from design to on-call" is supported, by the fact that starts with "Migrated 9 services from virtu": the result has Example Logistics first, and `lines` has every line of Acme Robotics before the ones of Example Logistics
- [x] With `GIVEN`, the drafts `APPROVED`, "Designed an event pipeline.", "Designed a pipeline.", and a judge that answers "Unclear." to every text that starts with "Designed a" → `dropped` has 1 line, its text is "Designed a pipeline.", and its `rejected` has 3 entries
- [x] With `FITS`, and a judge that accepts everything → `dropped == ()` and every `rejected == ()`
- [x] Every ID in `requirements`, `lines` and `dropped` is in `facts`, and `facts` has no other
- [x] `Example.model_validate_json(example.model_dump_json()) == example`
- [x] The JSON contains neither "ada@example.com" nor "example.com/ada", which is in the evidence
- [x] The full check passes

## Not in this task

Files, commands, the database and the site. Do not change the pipeline or `cv_lines`.

## For the owner

Nothing.

## Report (executor)

- `example.py` has the types of the card and `build_example`. 19 tests cover it, and some compare the order of the lines with the document of the PDF.
- Full check with the database: lint, formatting and types pass; 782 tests passed and 23 were skipped, which need the real embedding model.
- The order of the jobs is a second copy of the rule in `_entries` of `render/document.py`. Two tests fail if only one of them changes.
- The title of a fact is the original one, not the localized title of a variant. It would matter for examples in Spanish.
- `DomainModel` removes the spaces at both ends of a text, so T-06 has to pass the posting as it is stored.
- Written by Claude Opus 5.6. Reviewed by the coordinator and by a session of the local model, with no defects.
