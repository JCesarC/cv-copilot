"""The key in front of the HTTP server, with a real MCP request."""

from collections.abc import Iterator
from typing import Any, cast

import pytest
from starlette.testclient import TestClient

from copilot.mcp.http import MIN_KEY_LENGTH, build_app
from copilot.mcp.server import build_server
from copilot.mcp.tools import Copilot

KEY = "k" * MIN_KEY_LENGTH
LIST_TOOLS = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
ACCEPT = {"Accept": "application/json, text/event-stream"}


@pytest.fixture
def client() -> Iterator[TestClient]:
    # Listing the tools calls none of them.
    server = build_server(cast(Copilot, object()))
    with TestClient(build_app(server, KEY), base_url="http://demo.example") as client:
        yield client


def test_a_request_with_the_key_reaches_the_tools(client: TestClient) -> None:
    response = client.post(
        "/mcp", json=LIST_TOOLS, headers={**ACCEPT, "Authorization": f"Bearer {KEY}"}
    )

    assert response.status_code == 200
    tools: list[dict[str, Any]] = response.json()["result"]["tools"]
    assert "generate_cv" in {tool["name"] for tool in tools}
    assert not {tool["name"] for tool in tools} & {"approve_cv", "approve"}


@pytest.mark.parametrize(
    "authorization",
    [None, "", KEY, f"Basic {KEY}", "Bearer ", f"Bearer {KEY[:-1]}", f"Bearer {KEY}x"],
)
def test_a_request_without_the_key_is_refused(
    client: TestClient, authorization: str | None
) -> None:
    headers = dict(ACCEPT)
    if authorization is not None:
        headers["Authorization"] = authorization

    response = client.post("/mcp", json=LIST_TOOLS, headers=headers)

    assert response.status_code == 401
    assert "generate_cv" not in response.text


def test_only_the_health_check_is_open(client: TestClient) -> None:
    assert client.get("/health").status_code == 200
    assert client.get("/health/").status_code == 401
    assert client.get("/").status_code == 401


@pytest.mark.parametrize("key", ["", "short", "k" * (MIN_KEY_LENGTH - 1)])
def test_the_server_does_not_start_without_a_long_key(key: str) -> None:
    server = build_server(cast(Copilot, object()))

    with pytest.raises(ValueError, match="COPILOT_MCP_KEY"):
        build_app(server, key)
