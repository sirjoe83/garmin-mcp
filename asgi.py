"""Remote-Variante des Garmin-MCP-Servers (Streamable HTTP) für Vercel.

Jede Anfrage braucht den Header `Authorization: Bearer <MCP_AUTH_TOKEN>`.
"""

from __future__ import annotations

import hmac
import logging
import os

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from garmin_core import mcp

_LOGGER = logging.getLogger(__name__)
MIN_TOKEN_LENGTH = 32


def _is_authorized(header: str | None) -> bool:
    """Prüft den Authorization-Header. Ohne brauchbares MCP_AUTH_TOKEN wird alles abgelehnt."""
    expected = os.environ.get("MCP_AUTH_TOKEN", "").strip()
    if len(expected) < MIN_TOKEN_LENGTH:
        _LOGGER.error("MCP_AUTH_TOKEN fehlt oder ist kürzer als %d Zeichen", MIN_TOKEN_LENGTH)
        return False
    scheme, _, token = (header or "").partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(token.strip().encode(), expected.encode())


class BearerTokenMiddleware:
    """Lässt nur Anfragen mit gültigem Token durch, unabhängig vom Pfad."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Lifespan ist kein Request: Start und Ende der App müssen durchgereicht werden.
        if scope["type"] == "lifespan" or (
            scope["type"] == "http" and _is_authorized(Headers(scope=scope).get("authorization"))
        ):
            await self.app(scope, receive, send)
        elif scope["type"] == "http":
            response = JSONResponse({"error": "unauthorized"}, 401, headers={"WWW-Authenticate": "Bearer"})
            await response(scope, receive, send)


def create_app() -> ASGIApp:
    return BearerTokenMiddleware(
        mcp.streamable_http_app(
            streamable_http_path="/mcp",
            stateless_http=True,  # Anfragen können auf verschiedenen Instanzen landen
            json_response=True,
            # Schaltet die nur für localhost gedachte Host-Prüfung des SDK ab, die sonst die
            # Vercel-Domain ablehnt. Den Zugriff schützt das Token.
            host="0.0.0.0",
        )
    )


app = create_app()
