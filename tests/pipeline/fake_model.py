"""Answers for the three prompts of the pipeline, behind the stub server.

By default it is a perfect model: it finds what the test says, keeps every approved text and accepts
every line. A test replaces the part it is about.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from anthropic_stub import StubServer

from copilot.pipeline import coverage, drafting
from copilot.validation import judge

type Line = dict[str, Any]
"""A line as the prompt shows it."""


def _keep(line: Line) -> str:
    return str(line["approved_text"])


def _accept(line: Line) -> str | None:
    return None


@dataclass
class FakeModel:
    support: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    """For a requirement text, the start of the summaries of its facts. The rest are gaps."""
    draft: Callable[[Line], str] = _keep
    judge: Callable[[Line], str | None] = _accept
    """The reason to reject a line, or None."""
    calls: list[tuple[str, Any]] = field(default_factory=list)
    """Name and prompt of each request."""

    def server(self) -> StubServer:
        return StubServer(answer=self._answer)

    def prompts(self, name: str) -> list[Any]:
        return [prompt for called, prompt in self.calls if called == name]

    def _answer(self, request: dict[str, Any]) -> object:
        prompt = json.loads(request["messages"][0]["content"])
        match request["system"]:
            case coverage.SYSTEM_PROMPT:
                self.calls.append(("coverage", prompt))
                return {"requirements": [self._cover(r, prompt) for r in prompt["requirements"]]}
            case drafting.SYSTEM_PROMPT:
                self.calls.append(("draft", prompt))
                return {
                    "lines": [
                        {"line": line["line"], "text": self.draft(line)} for line in prompt["lines"]
                    ]
                }
            case judge.SYSTEM_PROMPT:
                self.calls.append(("judge", prompt))
                return {"verdicts": [self._verdict(line) for line in prompt["lines"]]}
        raise AssertionError("unknown prompt")

    def _cover(self, requirement: Line, prompt: Any) -> object:
        starts = self.support.get(requirement["text"], ())
        facts = [
            reference
            for start in starts
            for reference in requirement["facts"]
            if prompt["facts"][reference]["summary"].startswith(start)
        ]
        return {
            "requirement": requirement["requirement"],
            "rationale": "Because the test says so.",
            "status": "covered" if facts else "gap",
            "facts": facts,
        }

    def _verdict(self, line: Line) -> object:
        reason = self.judge(line)
        return {"line": line["line"], "reason": reason or "Same.", "supported": reason is None}
