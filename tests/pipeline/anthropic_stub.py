"""The real SDK client with a fake server, to test what is sent and how answers are read.

It says nothing about the quality of the model. That is what the evals measure.
"""

import json
from dataclasses import dataclass, field
from typing import Any

import httpx2
from anthropic import Anthropic, DefaultHttpxClient


@dataclass
class StubServer:
    answer: object = None
    """Sent as JSON, or as it is when it is a string. A function gets the request and returns it."""
    stop_reason: str = "end_turn"
    status: int = 200
    requests: list[dict[str, Any]] = field(default_factory=list)

    def client(self) -> Anthropic:
        transport = httpx2.MockTransport(self._respond)
        return Anthropic(
            api_key="test", max_retries=0, http_client=DefaultHttpxClient(transport=transport)
        )

    def _respond(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        if self.status != 200:
            error = {"type": "api_error", "message": "stub error"}
            return httpx2.Response(self.status, json={"type": "error", "error": error})
        answer = self.answer(self.requests[-1]) if callable(self.answer) else self.answer
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return httpx2.Response(
            200,
            json={
                "id": "msg_stub",
                "type": "message",
                "role": "assistant",
                "model": self.requests[-1]["model"],
                "content": [
                    {"type": "thinking", "thinking": "", "signature": "stub"},
                    {"type": "text", "text": text},
                ],
                "stop_reason": self.stop_reason,
                "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )
