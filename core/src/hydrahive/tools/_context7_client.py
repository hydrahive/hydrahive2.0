"""HTTP-Helfer für die Context7-Tools (context7_search, context7_docs).

Fester Host (context7.com) — kein SSRF-Risiko, keine vom Agenten gesteuerte URL.
Der API-Schlüssel kommt — wenn vorhanden — aus dem Credential-Store des Nutzers
(Standard-Profilname settings.context7_credential) und wird NIE geloggt, NIE in
ein ToolResult oder eine Fehlermeldung aufgenommen.
"""
from __future__ import annotations

import json
import logging

import httpx

from hydrahive.credentials import get_credential
from hydrahive.settings import settings

logger = logging.getLogger(__name__)

BASE_URL = "https://context7.com/api/v2"
TIMEOUT = 30.0
MAX_RESPONSE_BYTES = 2_000_000  # Antwortgröße begrenzen (Auftrag: max. 2 MB lesen)


class Context7Error(Exception):
    """Schlüsselfreie Fehlermeldung für den Agenten."""


def auth_header(user_id: str) -> tuple[dict[str, str], bool]:
    """(headers, anonymous). anonymous=True heißt: kein Credential gefunden,
    Anfrage läuft ohne Authorization-Header (strengeres Rate-Limit bei context7.com)."""
    cred_name = settings.context7_credential
    cred = get_credential(user_id, cred_name)
    if cred and cred.value:
        return {"Authorization": f"Bearer {cred.value}"}, False
    return {}, True


async def _get_capped(path: str, params: dict, headers: dict) -> bytes:
    """GET gegen context7.com, Antwort auf MAX_RESPONSE_BYTES begrenzt gelesen.

    Liefert die rohen Bytes zurück oder wirft Context7Error — nie den Schlüssel
    im Text (der steckt nur im Header, der hier nie ausgegeben wird)."""
    url = f"{BASE_URL}{path}"
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            async with client.stream("GET", url, params=params, headers=headers) as r:
                if r.status_code == 429:
                    retry_after = r.headers.get("Retry-After", "").strip()
                    wait = f" (Wartezeit laut Server: {retry_after}s)" if retry_after else ""
                    raise Context7Error(f"Context7: Rate-Limit erreicht{wait} — bitte später erneut versuchen")
                if r.status_code != 200:
                    raise Context7Error(f"Context7: HTTP {r.status_code}")
                chunks: list[bytes] = []
                total = 0
                async for chunk in r.aiter_bytes():
                    chunks.append(chunk)
                    total += len(chunk)
                    if total >= MAX_RESPONSE_BYTES:
                        break
                return b"".join(chunks)[:MAX_RESPONSE_BYTES]
    except httpx.HTTPError as e:
        raise Context7Error(f"Context7 nicht erreichbar ({type(e).__name__})") from None


async def get_json(path: str, params: dict, headers: dict) -> dict:
    raw = await _get_capped(path, params, headers)
    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        raise Context7Error("Context7-Antwort kein JSON") from None


async def get_text(path: str, params: dict, headers: dict) -> str:
    raw = await _get_capped(path, params, headers)
    return raw.decode("utf-8", errors="replace")
