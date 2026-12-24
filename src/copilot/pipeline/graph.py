"""The state machine that turns the facts found for a posting into checked CV lines.

    assess coverage -> select -> draft -> validate -> judge -> fit the skills, or back to draft

It reads neither the database nor files: `copilot.pipeline.generation` loads the input and stores
the result. That way the tests and the evals run exactly the same graph (docs/spec.md, section 6).
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum
from typing import Literal, TypedDict

from anthropic import Anthropic
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context

from copilot.domain import (
    MAX_LINE_ATTEMPTS,
    DraftLine,
    Fact,
    FactVariant,
    Language,
    PostingRequirement,
    Rejection,
    Requirement,
    RequirementCoverage,
    Role,
    Section,
    Summary,
    Technology,
)
from copilot.pipeline.coverage import Candidates, assess_coverage
from copilot.pipeline.drafting import DraftRequest, draft_texts
from copilot.pipeline.selection import (
    SKILL_SEPARATOR,
    PageCounter,
    PlannedLine,
    Selection,
    fit_skills,
    select_lines,
    skills_line,
)
from copilot.validation import check_details, judge_lines, validate_cv_line


@dataclass(frozen=True)
class TailoringInput:
    requirements: tuple[PostingRequirement, ...]
    candidates: Candidates
    facts: tuple[Fact, ...]
    """The verified facts, not only the ones that the search found."""
    variants: tuple[FactVariant, ...]
    technologies: tuple[Technology, ...]
    """The whole vocabulary of the fact base."""
    language: Language
    role: Role
    """It decides which phrasing of a fact goes first."""
    count_pages: PageCounter
    """How long a CV is. A function, so that the contact details, which take room too, are not part
    of the state."""
    today: date
    summary: Summary | None = None
    """The approved one for the role of the posting. Without it, the CV has no summary."""


class Outcome(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DROPPED = "dropped"


@dataclass(frozen=True)
class Failure:
    text: str
    rejections: tuple[Rejection, ...]


@dataclass(frozen=True)
class LineProgress:
    """A line on its way through the checks."""

    plan: PlannedLine
    draft: str | None = None
    """The text under review, or the accepted one."""
    failures: tuple[Failure, ...] = ()
    accepted: bool = False

    @property
    def outcome(self) -> Outcome:
        if self.accepted:
            return Outcome.ACCEPTED
        # A summary has a single try. Its text cannot change, so another one would only be a second
        # chance to find the judge in a better mood.
        tries = 1 if self.plan.section is Section.SUMMARY else MAX_LINE_ATTEMPTS
        return Outcome.DROPPED if len(self.failures) >= tries else Outcome.PENDING

    @property
    def attempts(self) -> int:
        return len(self.failures) + self.accepted

    @property
    def text(self) -> str:
        """The accepted text, or the last one that was tried."""
        if self.draft is not None:
            return self.draft
        return self.failures[-1].text if self.failures else self.plan.source

    @property
    def line(self) -> DraftLine:
        return self.plan.with_text(self.text)

    def rejected(self, *rejections: Rejection) -> "LineProgress":
        failure = Failure(self.text, rejections)
        return replace(self, draft=None, failures=(*self.failures, failure))


@dataclass(frozen=True)
class TailoringResult:
    coverage: tuple[RequirementCoverage, ...]
    lines: tuple[LineProgress, ...]
    """Accepted and dropped lines, in the order to print them."""
    without_variant: tuple[Fact, ...]
    left_out: tuple[Fact, ...]

    @property
    def accepted(self) -> tuple[LineProgress, ...]:
        return tuple(line for line in self.lines if line.outcome is Outcome.ACCEPTED)

    @property
    def dropped(self) -> tuple[LineProgress, ...]:
        return tuple(line for line in self.lines if line.outcome is Outcome.DROPPED)


class State(TypedDict, total=False):
    input: TailoringInput
    coverage: tuple[RequirementCoverage, ...]
    selection: Selection
    lines: tuple[LineProgress, ...]


@dataclass(frozen=True)
class Context:
    client: Anthropic


def _assess(state: State, runtime: Runtime[Context]) -> State:
    given = state["input"]
    coverage = assess_coverage(
        runtime.context.client,
        given.requirements,
        given.facts,
        given.candidates,
        today=given.today,
    )
    return {"coverage": coverage}


def _select(state: State) -> State:
    given = state["input"]
    selection = select_lines(
        facts=given.facts,
        variants=given.variants,
        requirements=given.requirements,
        coverage=state["coverage"],
        language=given.language,
        role=given.role,
        count_pages=given.count_pages,
        summary=given.summary,
    )
    return {"selection": selection, "lines": tuple(map(LineProgress, selection.lines))}


def _draft(state: State, runtime: Runtime[Context]) -> State:
    """Write the next draft of every pending line. Finished lines are not touched."""
    texts = {requirement.id: requirement.text for requirement in state["input"].requirements}

    def request(line: LineProgress) -> DraftRequest:
        return DraftRequest(
            section=line.plan.section,
            approved=line.plan.source,
            requirements=tuple(
                texts[item.requirement_id]
                for item in state["coverage"]
                if set(item.fact_ids) & set(line.plan.fact_ids)
            ),
            rejected=tuple((failure.text, failure.rejections) for failure in line.failures),
        )

    pending = [line for line in state["lines"] if line.outcome is Outcome.PENDING]
    to_model = [line for line in pending if not _uses_approved_text(line)]
    drafts = draft_texts(
        runtime.context.client,
        [request(line) for line in to_model],
        language=state["input"].language,
    )
    drafted = {line.plan: text for line, text in zip(to_model, drafts, strict=True)}
    return {
        "lines": _update(
            state["lines"],
            lambda line: replace(line, draft=drafted.get(line.plan, line.plan.source)),
        )
    }


def _uses_approved_text(line: LineProgress) -> bool:
    """Whether the next draft is the approved text itself, without asking the model."""
    if not line.failures:
        # There is nothing to adapt in the name of a degree or in a list of skills.
        return line.plan.section not in (Section.EXPERIENCE, Section.PROJECTS)
    # A good fact must not be lost to bad rewrites: the last try is the text that was approved.
    tried = {failure.text for failure in line.failures}
    return len(line.failures) == MAX_LINE_ATTEMPTS - 1 and line.plan.source not in tried


def known_technologies(
    technologies: Iterable[Technology], requirements: Iterable[Requirement]
) -> list[Technology]:
    """What rule 3 has to recognize: the fact base, and also the posting.

    The technologies of the posting are the likeliest to leak into a draft.
    """
    asked = (Technology(name=name) for item in requirements for name in item.technologies)
    return [*technologies, *asked]


def _validate(state: State) -> State:
    given = state["input"]
    known = known_technologies(given.technologies, given.requirements)

    def check(line: LineProgress) -> LineProgress:
        rejections = validate_cv_line(
            line.line,
            given.facts,
            known_technologies=known,
            variants=given.variants,
            language=given.language,
            summary=given.summary,
        )
        # When the approved text itself was rejected, the part to cut can be one of its details.
        if all(failure.text != line.plan.source for failure in line.failures):
            lost = check_details(line.line, line.plan.source, given.facts, known)
            rejections = (*rejections, lost) if lost else rejections
        return line.rejected(*rejections) if rejections else line

    return {"lines": _update(state["lines"], check)}


def _judge(state: State, runtime: Runtime[Context]) -> State:
    """Judge the drafts that passed the deterministic rules. The others have no draft left."""
    waiting = [
        line
        for line in state["lines"]
        if line.outcome is Outcome.PENDING and line.draft is not None
    ]
    verdicts = judge_lines(
        runtime.context.client, [line.line for line in waiting], state["input"].facts
    )
    rejections = {line.plan: verdict for line, verdict in zip(waiting, verdicts, strict=True)}

    def decide(line: LineProgress) -> LineProgress:
        if line.draft is None:
            return line
        rejection = rejections[line.plan]
        return line.rejected(rejection) if rejection else replace(line, accepted=True)

    return {"lines": _update(state["lines"], decide)}


def _update(
    lines: tuple[LineProgress, ...], change: Callable[[LineProgress], LineProgress]
) -> tuple[LineProgress, ...]:
    return tuple(change(line) if line.outcome is Outcome.PENDING else line for line in lines)


def route_after_checks(state: State) -> Literal["draft", "finished"]:
    """Draft again while a line has tries left. Accepted and dropped lines stay as they are."""
    pending = any(line.outcome is Outcome.PENDING for line in state["lines"])
    return "draft" if pending else "finished"


def _fit(state: State) -> State:
    """Leave the skills that fit in the page, now that no other line can change."""
    selection = state["selection"]
    accepted = [line for line in state["lines"] if line.accepted]
    listed = next((line for line in accepted if line.plan.section is Section.SKILLS), None)
    if listed is None:
        return {}
    # A retry can have removed names from the list.
    names = set(listed.text.split(SKILL_SEPARATOR))
    skills = fit_skills(
        [skill for skill in selection.skills if skill.name in names],
        [line.line for line in accepted if line is not listed],
        pages=selection.pages,
        count_pages=state["input"].count_pages,
    )
    if not skills or len(skills) == len(names):
        return {}
    # The plan is cut at the same skill, so that the result does not show this as a rewrite.
    last = selection.skills.index(skills[-1])
    fitted = replace(
        listed,
        plan=skills_line(selection.skills[: last + 1]),
        draft=skills_line(skills).source,
    )
    return {"lines": tuple(fitted if line is listed else line for line in state["lines"])}


def _build_graph() -> CompiledStateGraph[State, Context, State, State]:
    graph = StateGraph(State, context_schema=Context)
    graph.add_node("assess", _assess)
    graph.add_node("select", _select)
    graph.add_node("draft", _draft)
    graph.add_node("validate", _validate)
    graph.add_node("judge", _judge)
    graph.add_node("fit", _fit)
    graph.add_edge(START, "assess")
    graph.add_edge("assess", "select")
    graph.add_edge("select", "draft")
    graph.add_edge("draft", "validate")
    graph.add_edge("validate", "judge")
    graph.add_conditional_edges("judge", route_after_checks, {"draft": "draft", "finished": "fit"})
    graph.add_edge("fit", END)
    return graph.compile()


GRAPH = _build_graph()


def tailor(client: Anthropic, given: TailoringInput) -> TailoringResult:
    """Run the pipeline. Every line of the result was either accepted or dropped."""
    # LangGraph sends its state to LangSmith when LANGSMITH_TRACING is set, maybe for another
    # project. The state has the facts, and the Anthropic API is the only exception to section 10.
    with tracing_context(enabled=False):
        state = GRAPH.invoke({"input": given}, context=Context(client))
    return TailoringResult(
        coverage=state["coverage"],
        lines=state["lines"],
        without_variant=state["selection"].without_variant,
        left_out=state["selection"].left_out,
    )
