"""Browser-Erweiterung E1: Koppeln, gekoppelte Browser verwalten, Status (Zieldokument browser-erweiterung.md §5.1).

- ``POST /pairing-codes``, ``GET /keys``, ``DELETE /keys/{key_id}``: nur mit Login-Sitzung (``require_session_principal``),
  nie mit API-Key und nie mit einem Browser-Schlüssel.
- ``POST /pair``: offen (der Browser hat noch keinen Schlüssel), prüft selbst den Einmal-Code. Rate-Limit je IP; jeder
  Fehler ist dieselbe Antwort (401 ``pairing_code_invalid``), damit man nicht erfährt, warum ein Code nicht gilt.
- ``GET /status``: einzige Route, die einen Browser-Schlüssel annimmt (``require_browser_key``).
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from hydrahive._version import __version__
from hydrahive.api.middleware.auth import AuthPrincipal, require_principal, require_session_principal
from hydrahive.api.middleware.client_ip import client_ip
from hydrahive.api.middleware.errors import coded
from hydrahive.api.middleware.inbound_ratelimit import check_rate
from hydrahive.api.middleware.users import get_by_id
from hydrahive.api.version import current_status
from hydrahive.browser import keys, package, pairing
from hydrahive.browser.auth import require_browser_key

router = APIRouter(prefix="/api/browser", tags=["browser"])

PAIR_RATE_LIMIT = 10
PAIR_RATE_WINDOW = 60


class CreateCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ttl_seconds: int = Field(default=pairing.DEFAULT_TTL_SECONDS, ge=pairing.MIN_TTL_SECONDS, le=pairing.MAX_TTL_SECONDS)


class PairRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(max_length=256)
    device_name: str = Field(max_length=256)


@router.post("/pairing-codes", status_code=status.HTTP_201_CREATED)
def create_pairing_code(
    principal: Annotated[AuthPrincipal, Depends(require_session_principal)],
    response: Response,
    body: CreateCodeRequest | None = None,
) -> dict:
    created = pairing.create_code(user_id=principal.user_id, ttl_seconds=(body or CreateCodeRequest()).ttl_seconds)
    response.headers["Cache-Control"] = "no-store"
    return {"code": created.code, "expires_at": created.expires_at}


@router.post("/pair")
def pair(body: PairRequest, request: Request, response: Response) -> dict:
    allowed, retry_after = check_rate(f"browser-pair:{client_ip(request)}", limit=PAIR_RATE_LIMIT, window=PAIR_RATE_WINDOW)
    if not allowed:
        raise coded(status.HTTP_429_TOO_MANY_REQUESTS, "too_many_pairing_attempts", retry_after=retry_after)
    try:
        redeemed = pairing.redeem_code(body.code, device_name=body.device_name)
        new_key = keys.issue_key(user_id=redeemed.user_id, device_name=redeemed.device_name)
    except (pairing.PairingError, ValueError):
        # Unbekannt, abgelaufen, verbraucht, falsche Form, Nutzer inzwischen weg: immer dieselbe Antwort.
        raise coded(status.HTTP_401_UNAUTHORIZED, "pairing_code_invalid") from None
    user = get_by_id(redeemed.user_id)
    response.headers["Cache-Control"] = "no-store"
    return {"key": new_key.key, "key_id": new_key.key_id, "username": user["username"] if user else ""}


@router.get("/keys")
def list_browser_keys(principal: Annotated[AuthPrincipal, Depends(require_session_principal)]) -> list[dict]:
    return keys.list_keys(principal.user_id)


@router.delete("/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_browser_key(key_id: str, principal: Annotated[AuthPrincipal, Depends(require_session_principal)]) -> None:
    if not keys.revoke_key(user_id=principal.user_id, key_id=key_id):
        raise coded(status.HTTP_404_NOT_FOUND, "browser_key_not_found")


@router.get("/status")
def browser_status(identity: Annotated[keys.BrowserIdentity, Depends(require_browser_key)]) -> dict:
    commit, _behind = current_status()
    return {"ok": True, "username": identity.username, "device_name": identity.device_name,
            "version": __version__, "commit": commit}


@router.get("/extension.zip")
def download_extension(_principal: Annotated[AuthPrincipal, Depends(require_principal)]) -> Response:
    """Die Erweiterung als ZIP (§5.5): Login oder API-Key, nie ein Browser-Schlüssel (``require_principal`` weist ihn ab)."""
    try:
        built = package.build_zip()
    except package.ExtensionMissing:
        raise coded(status.HTTP_503_SERVICE_UNAVAILABLE, "browser_extension_missing") from None
    return Response(
        content=built.data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{built.filename}"', "Cache-Control": "no-store"},
    )
