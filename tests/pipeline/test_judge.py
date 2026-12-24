import json
from typing import Any

import pytest
from anthropic_stub import StubServer

from copilot.domain import DraftLine, LineRule, Section
from copilot.llm import LARGER_MODEL, MODE_VARIABLE, MODEL, LLMError, Mode
from copilot.validation import judge_lines
from evals.sample import load_sample_profile

PROFILE = load_sample_profile()
SEARCH = PROFILE.facts["acme-support-search"]
LATENCY = PROFILE.facts["acme-orders-latency"]
FACTS = tuple(PROFILE.facts.values())


@pytest.fixture(autouse=True)
def default_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(MODE_VARIABLE, raising=False)


def line(text: str, *facts: Any) -> DraftLine:
    return DraftLine(section=Section.EXPERIENCE, text=text, fact_ids=tuple(f.id for f in facts))


LINES = (line("Led the search", SEARCH), line("Cut the latency", LATENCY))


def verdict(reference: str, *, supported: bool, reason: str = "Because.") -> dict[str, Any]:
    return {"line": reference, "supported": supported, "reason": reason}


def test_each_line_gets_its_own_verdict() -> None:
    server = StubServer(
        answer={
            "verdicts": [
                verdict("L2", supported=True),
                verdict("L1", supported=False, reason="'Led', but the fact says contributed."),
            ]
        }
    )

    led, cut = judge_lines(server.client(), LINES, FACTS)

    assert cut is None
    assert led is not None
    assert led.rule is LineRule.MEANING
    assert led.reason == "'Led', but the fact says contributed."


def test_a_line_without_one_clear_verdict_is_rejected() -> None:
    server = StubServer(
        answer={
            "verdicts": [
                verdict("L1", supported=True),
                verdict("L1", supported=False),
                verdict("L3", supported=True),
            ]
        }
    )

    results = judge_lines(server.client(), LINES, FACTS)

    answered = "it answered for 'L1', 'L1', 'L3'"
    assert [r.reason for r in results if r] == [
        f"the judge gave no clear verdict for {reference}, {answered}" for reference in ("L1", "L2")
    ]


def test_the_judge_uses_the_larger_model() -> None:
    server = StubServer(answer={"verdicts": []})

    judge_lines(server.client(), LINES, FACTS)

    assert server.requests[0]["model"] == LARGER_MODEL


def test_the_economy_mode_judges_with_the_small_model_and_its_rules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(MODE_VARIABLE, "economy")
    server = StubServer(answer={"verdicts": []})

    judge_lines(server.client(), LINES, FACTS)
    judge_lines(server.client(), LINES, FACTS, mode=Mode.QUALITY)

    economy, quality = server.requests
    assert (economy["model"], economy["output_config"]["effort"]) == (MODEL, "high")
    assert (quality["model"], quality["output_config"]["effort"]) == (LARGER_MODEL, "medium")
    assert economy["system"].startswith(quality["system"])
    assert len(economy["system"]) > len(quality["system"])


@pytest.mark.parametrize("mode", Mode)
def test_the_rules_for_headlines_reach_the_judge_in_every_mode(mode: Mode) -> None:
    server = StubServer({"verdicts": [verdict("L1", supported=True)]})

    judge_lines(server.client(), LINES[:1], FACTS, mode=mode)

    assert 'A line of the section "headline"' in server.requests[0]["system"]


def test_an_unknown_mode_is_an_error_before_any_call(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(MODE_VARIABLE, "cheap")
    server = StubServer(answer={"verdicts": []})

    with pytest.raises(LLMError, match="economy"):
        judge_lines(server.client(), LINES, FACTS)
    assert not server.requests


def test_the_judge_sees_the_cited_facts_and_no_evidence() -> None:
    answer = {"verdicts": [verdict("L1", supported=True), verdict("L2", supported=True)]}
    server = StubServer(answer=answer)

    judge_lines(server.client(), LINES, FACTS)

    content = server.requests[0]["messages"][0]["content"]
    first, second = json.loads(content)["lines"]
    assert [fact["summary"] for fact in first["facts"]] == [SEARCH.summary]
    assert second["facts"][0]["dates"] == "March 2022 – Present"  # noqa: RUF001
    assert "p95 latency after: 200 millisecond" in second["facts"][0]["metrics"]
    assert LATENCY.evidence
    assert "example.com" not in content


def test_no_lines_need_no_call() -> None:
    server = StubServer()

    assert judge_lines(server.client(), (), FACTS) == ()
    assert server.requests == []
