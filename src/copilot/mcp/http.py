"""The MCP server over HTTP, behind a shared key, for the demo (docs/spec.md, section 11).

The key is the whole access control, so the server does not start without a long one. TLS is left
to what is in front of the server: it must not be reachable over plain HTTP from the internet.
"""

import hmac

from mcp.server.mcpserver import MCPServer
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

KEY_VARIABLE = "COPILOT_MCP_KEY"
MIN_KEY_LENGTH = 32

HEALTH_PATH = "/health"
"""Open without a key and without a database query, so that a check does not wake Aurora."""

WAIT_SECONDS = 20.0
"""API Gateway gives up on a request after 30 seconds (docs/adr/0020)."""


class KeyRequired:
    """Answers 401 to every HTTP request without `Authorization: Bearer <key>`."""

    def __init__(self, app: ASGIApp, key: str) -> None:
        if len(key) < MIN_KEY_LENGTH:
            raise ValueError(f"{KEY_VARIABLE} needs at least {MIN_KEY_LENGTH} characters")
        self._app = app
        self._expected = key.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Only the start and the stop of the server are not requests of someone.
        if scope["type"] != "lifespan" and not self._allowed(scope):
            response = PlainTextResponse(
                "Unauthorized", status_code=401, headers={"WWW-Authenticate": "Bearer"}
            )
            await response(scope, receive, send)
            return
        await self._app(scope, receive, send)

    def _allowed(self, scope: Scope) -> bool:
        headers = [value for name, value in scope["headers"] if name == b"authorization"]
        if len(headers) != 1:
            return False
        scheme, _, token = headers[0].partition(b" ")
        return scheme.lower() == b"bearer" and hmac.compare_digest(token.strip(), self._expected)


def build_app(server: MCPServer, key: str) -> ASGIApp:
    """The tools at `/mcp`, with a key, and the health check."""
    # Stateless and plain JSON: no session to lose and no stream to keep open behind a gateway.
    # The host is not local, so the SDK does not check the Host header. The key covers what that
    # check is for: a web page that makes a browser call the server does not know the key.
    app = server.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0")
    protected = KeyRequired(app, key)

    async def route(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] == HEALTH_PATH:
            await PlainTextResponse("ok")(scope, receive, send)
        else:
            await protected(scope, receive, send)

    return route
