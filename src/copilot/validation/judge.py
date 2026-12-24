"""Rule 5: a model checks that a line means the same as the facts it cites.

It runs after the deterministic rules, on lines whose numbers and names are already right. It sees
the line and its facts, and nothing about the posting or about how the line was drafted: knowing
what the company wants to read is a reason to be lenient.
"""

import json
from collections.abc import Iterable, Sequence

from anthropic import Anthropic

from copilot.domain import DomainModel, DraftLine, Fact, LineRule, Rejection
from copilot.facts.payload import fact_payload
from copilot.llm import Mode, generate, review_call

SYSTEM_PROMPT = """\
You check the lines of a CV before a company reads them. Each line comes with the facts it is \
based on, which are true and are all that is known. Decide for each line whether a careful \
interviewer who knows the facts would find that the line claims something they do not say.

supported is false if the line
- gives the person a bigger part than the facts do: "led", "owned" or "built" where they \
contributed, took part or maintained, or the work of a team as if it were of one person;
- attaches a number, a technology or a result to something else than the facts do, or turns \
around a before and an after;
- states a cause, a scope, a frequency or an outcome that the facts do not state;
- presents as current something that ended, or as finished something in progress;
- names a company, a product or a person that is not in the facts;
- presents a fact of kind "project", which was built outside a job, as work for an employer or a \
client;
- leaves out something without which the rest reads as a bigger or a different claim.

supported is true if the line says the same with other words, or says less. Leaving out details, \
context or results is fine when what remains is still true. Style, grammar and how impressive the \
line is do not matter.

A line of the section "skills" is a list of technologies. It only claims that the person has \
worked with each one, so each one has to be in the technologies of the facts.

A line of the section "headline" goes under the name and says what kind of work the person does. \
It is not the title of a job that they held, so another name for the same work is fine. \
supported is false if it names a field, a technology or a level that the facts do not show, or \
presents something studied or built outside a job as the person's profession.

A line of the section "summary" opens the CV and describes the person from several facts at \
once. Every claim in it needs at least one fact that says it. Naming the kind of work in general \
words is fine if the facts show it. supported is false if it
- joins facts into something that none of them says, such as the result of one with the technology \
of another, or a total of years;
- turns something done once, studied or built outside a job into regular professional work;
- claims a level or a position that the facts do not give, such as "expert" or "manager". Another \
name for the same work is fine: a developer can be called an engineer.

The dates, the title and the organization of the facts are printed next to the line, so a \
line does not have to repeat them. A headline and a summary are the exception, because they stand \
alone.

Give exactly one verdict for each line, even if it has several problems, with the reason in one \
sentence. In "line", copy only the reference of the line, such as L1. If supported is false, quote \
the words that are the problem and say what the facts say instead, so that the line can be \
corrected.\
"""


ECONOMY_RULES = """\
Before each verdict, compare the line with its facts one claim at a time. Compare what they mean, \
not their words.
- A result, such as something faster, cheaper or shorter: find what the facts say produced it. If \
they name several changes and the line leaves one of them out, supported is false. A line that \
names all of them is supported, also when one verb covers them loosely.
- A phrase added to a result, such as "in" or "with" a tool: the facts must attach that tool to \
that same result, not only mention it.
- A line that is shorter than its fact: read what is left on its own. If a reader would now \
believe something that the whole fact does not say, supported is false.\
"""
"""Added for the small model, which accepted lines like these (docs/adr/0015)."""


class Verdict(DomainModel):
    line: str
    """Its reference in the prompt, such as L1."""
    reason: str
    supported: bool


class Verdicts(DomainModel):
    verdicts: tuple[Verdict, ...]


def judge_lines(
    client: Anthropic,
    lines: Sequence[DraftLine],
    facts: Iterable[Fact],
    *,
    mode: Mode | None = None,
) -> tuple[Rejection | None, ...]:
    """The rejection of each line, or None if it means the same as its facts.

    A line without exactly one verdict is rejected: silence is not an approval.
    """
    if not lines:
        return ()
    by_id = {fact.id: fact for fact in facts}
    references = [f"L{number}" for number in range(1, len(lines) + 1)]
    prompt = {
        "lines": [
            {
                "line": reference,
                "section": line.section,
                "text": line.text,
                "facts": [fact_payload(by_id[fact_id]) for fact_id in line.fact_ids],
            }
            for reference, line in zip(references, lines, strict=True)
        ]
    }
    call = review_call(SYSTEM_PROMPT, economy_rules=ECONOMY_RULES, mode=mode)
    answer = generate(
        client,
        system=call.system,
        prompt=json.dumps(prompt, ensure_ascii=False, indent=1),
        output=Verdicts,
        model=call.model,
        effort=call.effort,
    )
    return tuple(_rejection(reference, answer.verdicts) for reference in references)


def _rejection(reference: str, verdicts: Sequence[Verdict]) -> Rejection | None:
    own = [verdict for verdict in verdicts if verdict.line == reference]
    if len(own) != 1:
        answered = ", ".join(repr(verdict.line) for verdict in verdicts) or "nothing"
        return Rejection(
            rule=LineRule.MEANING,
            reason=f"the judge gave no clear verdict for {reference}, it answered for {answered}",
        )
    if own[0].supported:
        return None
    return Rejection(
        rule=LineRule.MEANING, reason=own[0].reason or "the judge gave no reason for its rejection"
    )
