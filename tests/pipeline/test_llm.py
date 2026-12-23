import os
from pathlib import Path

import pytest
from anthropic_stub import StubServer
from pydantic import BaseModel

from copilot.llm import LLMError, create_client, generate


class Answer(BaseModel):
    word: str


def ask(server: StubServer) -> Answer:
    return generate(server.client(), system="Rules", prompt="Question", output=Answer)


def test_answer_is_parsed_into_the_requested_type() -> None:
    server = StubServer(answer={"word": "yes"})

    assert ask(server) == Answer(word="yes")
    request = server.requests[0]
    assert request["system"] == "Rules"
    assert request["messages"] == [{"role": "user", "content": "Question"}]
    assert request["output_config"]["format"]["schema"]["required"] == ["word"]


@pytest.mark.parametrize("reason", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_unfinished_answer_is_an_error_that_says_why(reason: str) -> None:
    with pytest.raises(LLMError, match=reason):
        ask(StubServer(answer='{"word": "ye', stop_reason=reason))


def test_answer_with_another_shape_is_an_error() -> None:
    with pytest.raises(LLMError, match="invalid answer"):
        ask(StubServer(answer={"number": 1}))


@pytest.mark.parametrize(
    ("status", "message"), [(401, "rejected the credentials"), (500, "call failed")]
)
def test_api_errors_are_reported(status: int, message: str) -> None:
    with pytest.raises(LLMError, match=message):
        ask(StubServer(status=status))


def test_missing_credentials_are_reported_before_any_call(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for variable in [name for name in os.environ if name.startswith("ANTHROPIC_")]:
        monkeypatch.delenv(variable)
    monkeypatch.setenv("HOME", str(tmp_path))  # Where `ant auth login` keeps its session.

    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY"):
        create_client()
