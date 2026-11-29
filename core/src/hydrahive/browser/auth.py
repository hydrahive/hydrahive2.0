"""``require_browser_key``: Abhängigkeit für die wenigen Routen, die einen Browser-Schlüssel annehmen.

Alle anderen Abhängigkeiten (``require_principal``, ``require_auth``, ``require_admin*``, ``require_session_principal``,
``vault/gate.py``) weisen ``hhb_`` über ``api/middleware/_resolve.py`` ab. Umgekehrt nimmt diese Abhängigkeit nur ``hhb_``.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from hydrahive.api.middleware._resolve import BROWSER_KEY_PREFIX
from hydrahive.api.middleware.errors import coded
from hydrahive.browser.keys import BrowserIdentity, verify_key

__all__ = ["BROWSER_KEY_PREFIX", "require_browser_key"]

_bearer = HTTPBearer(auto_error=False)


def require_browser_key(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> BrowserIdentity:
    """Gültiger Browser-Schlüssel im Bearer-Header oder 401 ``invalid_token`` (bei jedem Fehler, ohne Unterscheidung)."""
    token = creds.credentials if creds else ""
    identity = verify_key(token) if token.startswith(BROWSER_KEY_PREFIX) else None
    if identity is None:
        raise coded(status.HTTP_401_UNAUTHORIZED, "invalid_token")
    return identity
