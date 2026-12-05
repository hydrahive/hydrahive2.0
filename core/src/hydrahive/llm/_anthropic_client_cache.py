"""Ein AsyncAnthropic-Client je Schlüssel statt je Aufruf (Review Dez. 2026, Auftrag 2).

Ein neuer Client kostet ~15 ms synchron (blockiert den Event-Loop) und baut jedes Mal
eine neue TLS-Verbindung auf; geschlossen wurde er nie. Hier lebt pro Event-Loop und
„Platz“ (base_url, timeout, OAuth ja/nein, SDK-Klasse) genau EIN Client.

- Gleicher Schlüssel → dasselbe Objekt (Verbindungspool wird wiederverwendet).
- Anderer Schlüssel auf demselben Platz → sofort neuer Client; der alte wird aus dem
  Cache verworfen. Er wird nicht hart geschlossen, weil ein laufender Stream ihn noch
  halten kann – das SDK schließt ihn selbst, sobald die letzte Referenz weg ist.
- Pro Event-Loop getrennt (httpx-Pools sind an den Loop gebunden); ohne laufenden
  Loop wird nicht gecacht.
- Schlüssel liegen nie im Cache-Schlüssel, nur ein SHA-256-Fingerabdruck; nichts wird geloggt.
- Keep-Alive 60 s statt SDK-Standard 5 s (Nachreview #888): sonst spart der Cache den
  Verbindungsaufbau nur, wenn der nächste Aufruf binnen 5 s folgt. Sonst bleibt alles
  wie beim SDK-Standard (``DefaultAsyncHttpxClient``: Limits, follow_redirects,
  TCP-Keepalive, Proxys aus der Umgebung; Timeout wie übergeben).
"""
from __future__ import annotations

import asyncio
import functools
import hashlib
import weakref
from typing import Any

KEEPALIVE_EXPIRY = 60.0

_Slot = tuple[Any, str | None, float, bool]
_CACHE: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[_Slot, tuple[str, Any]]]" = (
    weakref.WeakKeyDictionary()
)


def _fingerprint(api_key: str, auth_token: str, headers: dict[str, str] | None) -> str:
    raw = "\0".join([api_key, auth_token, *(f"{k}={v}" for k, v in sorted((headers or {}).items()))])
    return hashlib.sha256(raw.encode()).hexdigest()


@functools.cache
def _keepalive_client_cls() -> type:
    import anthropic as _anthropic

    class _KeepAliveClient(_anthropic.DefaultAsyncHttpxClient):  # type: ignore[misc, valid-type]
        # Wie die SDK-interne AsyncHttpxClientWrapper: beim Aufräumen schließen. Einen über
        # http_client übergebenen Client schließt das SDK sonst nie.
        def __del__(self) -> None:
            if self.is_closed:
                return
            try:
                asyncio.get_running_loop().create_task(self.aclose())
            except Exception:
                pass

    return _KeepAliveClient


def _http_client(timeout: float) -> Any:
    """httpx-Client wie ``anthropic.DefaultAsyncHttpxClient``, nur mit längerem Keep-Alive."""
    import anthropic as _anthropic
    import httpx

    std = _anthropic.DEFAULT_CONNECTION_LIMITS
    limits = httpx.Limits(
        max_connections=std.max_connections,
        max_keepalive_connections=std.max_keepalive_connections,
        keepalive_expiry=KEEPALIVE_EXPIRY,
    )
    return _keepalive_client_cls()(timeout=timeout, limits=limits)


def get_client(
    *, api_key: str = "", auth_token: str = "", base_url: str | None = None,
    timeout: float = 300.0, default_headers: dict[str, str] | None = None,
) -> Any:
    """Liefert einen (ggf. gecachten) ``anthropic.AsyncAnthropic``."""
    import anthropic as _anthropic

    factory = _anthropic.AsyncAnthropic
    kwargs: dict[str, Any] = {"api_key": api_key, "timeout": timeout}
    if auth_token:
        kwargs["auth_token"] = auth_token
    if base_url:
        kwargs["base_url"] = base_url
    if default_headers:
        kwargs["default_headers"] = default_headers

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return factory(**kwargs, http_client=_http_client(timeout))

    slots = _CACHE.setdefault(loop, {})
    slot: _Slot = (factory, base_url, timeout, bool(auth_token))
    fp = _fingerprint(api_key, auth_token, default_headers)
    hit = slots.get(slot)
    if hit is not None and hit[0] == fp:
        return hit[1]
    client = factory(**kwargs, http_client=_http_client(timeout))
    slots[slot] = (fp, client)  # alter Client fällt raus → Schlüsselwechsel wirkt sofort
    return client


def clear() -> None:
    """Cache leeren (Tests)."""
    _CACHE.clear()
