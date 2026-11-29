from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel

from hydrahive.api.middleware import lockout
from hydrahive.api.middleware.client_ip import client_ip
from hydrahive.api.middleware.api_keys import create as create_key
from hydrahive.api.middleware.api_keys import delete as delete_key
from hydrahive.api.middleware.api_keys import list_keys
from hydrahive.api.middleware.auth import (
    AuthPrincipal,
    create_token,
    require_auth,
    require_session_principal,
)
from hydrahive.api.middleware.errors import coded
from hydrahive.api.middleware.users import verify

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    username: str
    role: str


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, request: Request) -> LoginResponse:
    ip = client_ip(request)
    locked, retry_after = lockout.is_locked(req.username, ip)
    if locked:
        exc = coded(status.HTTP_429_TOO_MANY_REQUESTS, "too_many_login_attempts", retry_after=retry_after)
        exc.headers = {"Retry-After": str(retry_after)}
        raise exc
    user = verify(req.username, req.password)
    if not user:
        lockout.record_failure(req.username, ip)
        raise coded(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
    lockout.reset(req.username, ip)
    token = create_token(user["username"], user["role"], user["user_id"])
    return LoginResponse(access_token=token, username=user["username"], role=user["role"])


@router.get("/me")
def me(auth: Annotated[tuple[str, str], Depends(require_auth)]) -> dict:
    """Wer bin ich? Antwort ``{username, role}`` für ein gültiges Token oder einen API-Key, sonst 401.

    Aufrufer: VR-Brille (hydrahive2-modules/vr), nicht entfernen. Die Brille prüft damit nach dem Pairing ihren
    API-Key (vr/tests/test_pairing.py). Das Kern-Frontend nutzt die Route nicht; Test: tests/test_auth_me_route.py.
    """
    username, role = auth
    return {"username": username, "role": role}


class CreateKeyRequest(BaseModel):
    name: str


@router.get("/apikeys")
def get_api_keys(auth: Annotated[tuple[str, str], Depends(require_auth)], mine: bool = False) -> list[dict]:
    """Admins sehen alle Keys, außer mit mine=true (Profilseite „Meine API-Keys“)."""
    username, role = auth
    return list_keys(username=None if role == "admin" and not mine else username)


@router.post("/apikeys", status_code=status.HTTP_201_CREATED)
def create_api_key(
    req: CreateKeyRequest,
    principal: Annotated[AuthPrincipal, Depends(require_session_principal)],
) -> dict:
    if not req.name.strip():
        raise coded(status.HTTP_400_BAD_REQUEST, "name_required")
    plain = create_key(
        req.name.strip(),
        principal.username,
        principal.role,
        principal.user_id,
    )
    return {"key": plain, "name": req.name.strip(), "username": principal.username}


@router.delete("/apikeys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_api_key(
    key_id: str,
    principal: Annotated[AuthPrincipal, Depends(require_session_principal)],
) -> None:
    ok = delete_key(key_id, username=None if principal.role == "admin" else principal.username)
    if not ok:
        raise coded(status.HTTP_404_NOT_FOUND, "key_not_found")
