"""Kopplungs-Codes für die Browser-Erweiterung (Muster ``compute/enrollment.py``).

Ein Code ist einmalig und kurz gültig (Standard 600 s, erlaubt 30–3600 s). Gespeichert wird nur der HMAC-Digest. Wer ihn
einlöst, bekommt vom Aufrufer (``keys.issue_key``) einen Browser-Schlüssel; Prüfen und Verbrauchen laufen im selben
``BEGIN IMMEDIATE``, zwei gleichzeitige Einlösungen können nie beide gelingen. Jeder Fehler (unbekannt, abgelaufen,
verbraucht, falsche Länge, nicht ASCII) ist derselbe ``PairingError``.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from hydrahive.db._utils import now_iso, uuid7
from hydrahive.db.connection import db
from hydrahive.settings import settings

MIN_TTL_SECONDS = 30
MAX_TTL_SECONDS = 3600
DEFAULT_TTL_SECONDS = 600
MIN_CODE_LENGTH = 32
MAX_CODE_LENGTH = 128
MAX_DEVICE_NAME_LENGTH = 64
CODE_RETENTION_DAYS = 7
_CONTEXT = b"hydrahive-browser-pairing-v1\0"


class PairingError(RuntimeError):
    def __init__(self) -> None:
        self.code = "pairing_code_invalid"
        super().__init__(self.code)


@dataclass(frozen=True)
class CreatedCode:
    code_id: str
    code: str
    expires_at: str


@dataclass(frozen=True)
class RedeemedCode:
    user_id: str
    device_name: str


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _stamp(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


def _clean_code(code: object) -> str:
    """Code vom Einfügen bereinigen (Leerzeichen, Zeilenumbruch) und prüfen; jeder Fehler ist derselbe."""
    if not isinstance(code, str):
        raise PairingError()
    code = code.strip()
    if not MIN_CODE_LENGTH <= len(code) <= MAX_CODE_LENGTH or not code.isascii() or not code.isprintable() or " " in code:
        raise PairingError()
    return code


def code_digest(code: str) -> str:
    return hmac.new(settings.secret_key.encode("utf-8"), _CONTEXT + code.encode("ascii"), hashlib.sha256).hexdigest()


def clean_device_name(name: str) -> str:
    if not isinstance(name, str):
        raise ValueError("device_name must be text")
    name = name.strip()
    if not name or len(name) > MAX_DEVICE_NAME_LENGTH or not name.isprintable():
        raise ValueError(f"device_name must contain 1-{MAX_DEVICE_NAME_LENGTH} printable characters")
    return name


def create_code(*, user_id: str, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> CreatedCode:
    if not isinstance(user_id, str) or not user_id:
        raise ValueError("user_id required")
    if not MIN_TTL_SECONDS <= ttl_seconds <= MAX_TTL_SECONDS:
        raise ValueError(f"ttl_seconds must be between {MIN_TTL_SECONDS} and {MAX_TTL_SECONDS}")
    code = secrets.token_urlsafe(32)
    code_id = uuid7()
    now = _utcnow()
    expires_at = _stamp(now + timedelta(seconds=ttl_seconds))
    cutoff = _stamp(now - timedelta(days=CODE_RETENTION_DAYS))
    with db() as conn:
        conn.execute(
            "DELETE FROM browser_pairing_codes WHERE expires_at < ? AND (consumed_at IS NULL OR consumed_at < ?)",
            (cutoff, cutoff),
        )
        conn.execute(
            "INSERT INTO browser_pairing_codes (code_id, code_hmac, user_id, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
            (code_id, code_digest(code), user_id, expires_at, now_iso()),
        )
    return CreatedCode(code_id, code, expires_at)


def _mark_consumed(conn: sqlite3.Connection, code_id: str, now: str) -> None:
    """Einziger Verbrauch eines Codes, in derselben BEGIN-IMMEDIATE-Transaktion wie die Suche."""
    result = conn.execute(
        "UPDATE browser_pairing_codes SET consumed_at = ? WHERE code_id = ? AND consumed_at IS NULL AND expires_at > ?",
        (now, code_id, now),
    )
    # Zweite, unabhängige Schicht neben der Prüfung in redeem_code: Auch wenn dort jemand etwas ändert, gelingt das
    # Verbrauchen nur einmal und nur vor Ablauf. Eigene Tests: test_mark_consumed_* in test_browser_pairing.py.
    if result.rowcount != 1:
        raise PairingError()


def redeem_code(code: str, *, device_name: str) -> RedeemedCode:
    code = _clean_code(code)
    device_name = clean_device_name(device_name)
    now = _stamp(_utcnow())
    with db(immediate=True) as conn:
        row = conn.execute(
            "SELECT code_id, user_id, expires_at, consumed_at FROM browser_pairing_codes WHERE code_hmac = ?",
            (code_digest(code),),
        ).fetchone()
        if row is None or row["consumed_at"] is not None or row["expires_at"] <= now:
            raise PairingError()
        _mark_consumed(conn, row["code_id"], now)
    return RedeemedCode(user_id=row["user_id"], device_name=device_name)
