"""Erste Einrichtung (Erststart-Assistent, docs/specs/erststart-assistent.md, Etappe E1).

Der Assistent erscheint für Admins, solange kein Sprachmodell eingerichtet ist. Dieser Router liefert nur den
leichten Status und das „Übersprungen“ pro Nutzer. Ob ein Sprachmodell eingerichtet ist, entscheidet allein
``_system_checks.check_llm_configured()`` – hier wird diese Logik nicht nachgebaut.
"""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from hydrahive.api.middleware.auth import require_admin, require_auth
from hydrahive.api.routes._system_checks import check_llm_configured
from hydrahive.db import user_preferences

router = APIRouter(prefix="/api/setup", tags=["setup"])

Reason = Literal["llm_no_config", "llm_no_model", "llm_no_provider"]
_REASONS: tuple[str, ...] = ("llm_no_config", "llm_no_model", "llm_no_provider")


class SetupStatus(BaseModel):
    llm_ready: bool
    reason: Reason | None = None
    is_admin: bool
    skipped: bool


class SkipBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skipped: bool = True


def _status(username: str, role: str) -> dict:
    check = check_llm_configured()
    ready = bool(check.get("ok"))
    reason: str | None = None
    if not ready:
        code = check.get("detail_code")
        # Unlesbare llm.json (Ausnahme im Check, nur `detail`) zählt wie „keine Konfiguration“.
        reason = code if code in _REASONS else "llm_no_config"
    return {
        "llm_ready": ready,
        "reason": reason,
        "is_admin": role == "admin",
        "skipped": bool(user_preferences.get(username).get("setup_skipped")),
    }


@router.get("/status", response_model=SetupStatus)
def setup_status(auth: Annotated[tuple[str, str], Depends(require_auth)]) -> dict:
    """Ist ein Sprachmodell eingerichtet, und hat dieser Nutzer den Assistenten übersprungen?"""
    username, role = auth
    return _status(username, role)


@router.put("/skip", response_model=SetupStatus)
def setup_skip(body: SkipBody, auth: Annotated[tuple[str, str], Depends(require_admin)]) -> dict:
    """„Übersprungen“ für den handelnden Admin setzen (``skipped=true``) oder zurücksetzen (``skipped=false``)."""
    username, role = auth
    user_preferences.patch(username, {"setup_skipped": body.skipped})
    return _status(username, role)
