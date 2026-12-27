"""Zugriff auf die Garmin-API: Token-Verwaltung und Aufrufe."""

from __future__ import annotations

import os
import threading
from typing import Any

from garmin_personal_api import (
    GarminPersonalApiClient,
    HttpError,
    PersonalApiAuthenticator,
    resolve_api_key,
)
from garmin_personal_api.constants import DEFAULT_BEARER_TOKEN_CACHE_FILE

# --------------------------------------------------------------------------- #
# Authentifizierung: API-Key -> Bearer-Token (24 h gültig, kein Refresh-Token)
# --------------------------------------------------------------------------- #
_lock = threading.Lock()
# Auf Vercel ist nur /tmp beschreibbar, deshalb ist der Cache-Pfad einstellbar.
_auth = PersonalApiAuthenticator(
    bearer_token_cache_file=os.environ.get("GARMIN_TOKEN_CACHE_FILE") or DEFAULT_BEARER_TOKEN_CACHE_FILE
)
_client: GarminPersonalApiClient | None = None


def _get_client(force_refresh: bool = False) -> GarminPersonalApiClient:
    """Liefert einen Client mit gültigem Token. Der Authenticator cached das Token
    auf Disk und holt ein neues, wenn weniger als 1 h Restlaufzeit bleibt."""
    global _client
    with _lock:
        token = _auth.obtain_token(resolve_api_key(), force_refresh=force_refresh)
        if _client is None:
            _client = GarminPersonalApiClient(token.access_token)
        else:
            _client.update_bearer_token(token.access_token)
        return _client


def call(fn_name: str, *args: Any, **kwargs: Any) -> Any:
    """Ruft eine Client-Methode auf; bei 401 einmal Token erneuern und wiederholen."""
    try:
        return getattr(_get_client(), fn_name)(*args, **kwargs)
    except HttpError as e:
        if e.status_code == 401:
            return getattr(_get_client(force_refresh=True), fn_name)(*args, **kwargs)
        raise
