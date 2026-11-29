"""Browser-Schlüssel ``hhb_<16 Hex>_<43 url-safe>`` (eigener Typ, nicht ``hhk_``).

Gespeichert wird nur der HMAC-Digest (Muster ``compute/enrollment.py``), nachgeschlagen wird über die 16-Hex-Kennung,
verglichen mit ``hmac.compare_digest``. Ein Schlüssel hat nie ein Passwort und nie eine Rolle; er gilt nur an Routen mit
``browser.auth.require_browser_key``. Er ist an die feste Nutzer-ID **und** den Namen beim Koppeln gebunden: Wird der
Nutzer gelöscht, umbenannt oder unter gleichem Namen neu angelegt (andere ID), ist der Schlüssel ungültig.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from hydrahive.browser.pairing import clean_device_name
from hydrahive.db._utils import now_iso
from hydrahive.db.connection import db
from hydrahive.settings import settings

PREFIX = "hhb_"
LAST_SEEN_INTERVAL = timedelta(seconds=60)
_CONTEXT = b"hydrahive-browser-key-v1\0"
_FORMAT = re.compile(r"^hhb_([0-9a-f]{16})_[A-Za-z0-9_-]{43}$")
_KEY_ID = re.compile(r"^[0-9a-f]{16}$")


@dataclass(frozen=True)
class IssuedKey:
    key_id: str
    key: str              # Klartext, nur hier und nur einmal
    device_name: str


@dataclass(frozen=True)
class BrowserIdentity:
    user_id: str
    username: str
    key_id: str
    device_name: str


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _stamp(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


def key_digest(plain: str) -> str:
    return hmac.new(settings.secret_key.encode("utf-8"), _CONTEXT + plain.encode("ascii"), hashlib.sha256).hexdigest()


def issue_key(*, user_id: str, device_name: str) -> IssuedKey:
    """Neuen Schlüssel für einen vorhandenen Nutzer ausstellen (nach erfolgreichem ``pairing.redeem_code``)."""
    from hydrahive.api.middleware.users import get_by_id

    device_name = clean_device_name(device_name)
    user = get_by_id(user_id) if isinstance(user_id, str) and user_id else None
    if user is None:
        raise ValueError("unknown user")
    key_id = secrets.token_hex(8)
    plain = f"{PREFIX}{key_id}_{secrets.token_urlsafe(32)}"
    with db() as conn:
        conn.execute(
            "INSERT INTO browser_keys (key_id, user_id, username, device_name, key_hmac, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (key_id, user["user_id"], user["username"], device_name, key_digest(plain), now_iso()),
        )
    return IssuedKey(key_id=key_id, key=plain, device_name=device_name)


def verify_key(plain: str) -> BrowserIdentity | None:
    """Identität zum Schlüssel oder ``None`` (falsch, widerrufen, Nutzer fehlt oder heißt anders als beim Koppeln)."""
    from hydrahive.api.middleware.users import get_by_id

    if not isinstance(plain, str) or not plain.isascii():
        return None
    match = _FORMAT.fullmatch(plain)
    if match is None:
        return None
    key_id = match.group(1)
    with db() as conn:
        row = conn.execute(
            "SELECT user_id, username, device_name, key_hmac, last_seen_at, revoked_at FROM browser_keys WHERE key_id = ?",
            (key_id,),
        ).fetchone()
    if row is None or row["revoked_at"] is not None:
        return None
    if not hmac.compare_digest(row["key_hmac"], key_digest(plain)):
        return None
    user = get_by_id(row["user_id"])
    if user is None or user["username"] != row["username"]:
        return None
    _touch(key_id, row["last_seen_at"])
    return BrowserIdentity(user_id=row["user_id"], username=row["username"], key_id=key_id, device_name=row["device_name"])


def _touch(key_id: str, last_seen_at: str | None) -> None:
    """„Zuletzt gesehen“ höchstens alle 60 s schreiben (kein Schreibzugriff bei jedem Abruf)."""
    now = _utcnow()
    if last_seen_at:
        try:
            if now - datetime.fromisoformat(last_seen_at.replace("Z", "+00:00")) < LAST_SEEN_INTERVAL:
                return
        except ValueError:
            pass
    with db() as conn:
        conn.execute("UPDATE browser_keys SET last_seen_at = ? WHERE key_id = ? AND revoked_at IS NULL", (_stamp(now), key_id))


def list_keys(user_id: str) -> list[dict]:
    """Eigene, nicht widerrufene Schlüssel (nie der Digest)."""
    with db() as conn:
        rows = conn.execute(
            "SELECT key_id, device_name, created_at, last_seen_at FROM browser_keys "
            "WHERE user_id = ? AND revoked_at IS NULL ORDER BY created_at, key_id",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def revoke_key(*, user_id: str, key_id: str) -> bool:
    """Eigenen Schlüssel widerrufen. ``False``, wenn er nicht dem Nutzer gehört, unbekannt oder schon widerrufen ist."""
    if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id):
        return False
    with db(immediate=True) as conn:
        result = conn.execute(
            "UPDATE browser_keys SET revoked_at = ? WHERE key_id = ? AND user_id = ? AND revoked_at IS NULL",
            (_stamp(_utcnow()), key_id, user_id),
        )
        return result.rowcount == 1
