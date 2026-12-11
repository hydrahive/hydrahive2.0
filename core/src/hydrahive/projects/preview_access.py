"""Zugang zur Testseite: privat/öffentlich + Durchreiche-Port (ziele/testbetrieb-projektagenten.md E2).

Eine Quelle der Wahrheit für die Heimnetz-Liste: dieselben Bereiche wie in
``installer/lib/nginx-project-preview.sh`` (HH_PREVIEW_HOME_NETS). Ändert sich eine Liste, muss die andere
mitgezogen werden – ein Test vergleicht beide Texte gegeneinander.

- ``preview_access()``: GUI-Einstellung "privat" (Standard) oder "öffentlich" (Till-Entscheidung 11.12.2026).
- ``preview_proxy_port()``: Port der nginx-Durchreiche (Standard 8445, einstellbar – Cloudflare leitet 8445 nicht
  durch, siehe ziele/testbetrieb-projektagenten.md §2).
- ``is_home_address()``: Prüft, ob eine Client-Adresse im Heimnetz/Tailnet/lokal liegt (für den Status
  "Browserzugang möglich" – HH-04/T08: getrennt von "Dienst antwortet" = reiner TCP-Connect).
"""
from __future__ import annotations

import ipaddress

ACCESS_PRIVATE = "private"
ACCESS_PUBLIC = "public"
DEFAULT_ACCESS = ACCESS_PRIVATE
DEFAULT_PROXY_PORT = 8445

# Exakt dieselben Bereiche wie HH_PREVIEW_HOME_NETS in installer/lib/nginx-project-preview.sh.
HOME_NETS: tuple[str, ...] = (
    "127.0.0.1/32", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
    "100.64.0.0/10", "fc00::/7", "fe80::/10", "fd7a:115c:a1e0::/48",
)
_NETWORKS = tuple(ipaddress.ip_network(n) for n in HOME_NETS)


def is_home_address(addr: str) -> bool:
    """True, wenn ``addr`` in einem der Heimnetz-/Tailnet-Bereiche liegt. Unparsbar → False (fail-closed)."""
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return False
    return any(ip in net for net in _NETWORKS)


_BOOL_TRUE = frozenset({"1", "true", "yes", "on"})


def preview_access() -> str:
    """GUI-Einstellung (Override → Env → Default 'private'). ``preview_public`` an → 'public', sonst 'private'."""
    from hydrahive.settings import overrides
    value = overrides.resolve("preview_public").strip().lower()
    return ACCESS_PUBLIC if value in _BOOL_TRUE else DEFAULT_ACCESS


def preview_proxy_port() -> int:
    """Port der nginx-Durchreiche (Override → Env → Default 8445). Ungültiger Wert fällt auf den Default zurück."""
    from hydrahive.settings import overrides
    raw = overrides.resolve("preview_proxy_port").strip()
    try:
        port = int(raw)
    except ValueError:
        return DEFAULT_PROXY_PORT
    return port if 1024 <= port <= 65535 else DEFAULT_PROXY_PORT


def browser_reachable(client_addr: str) -> bool:
    """Könnte EIN Browser mit dieser Adresse die Durchreiche erreichen? Öffentlich: immer ja. Privat: nur Heimnetz."""
    return True if preview_access() == ACCESS_PUBLIC else is_home_address(client_addr)
