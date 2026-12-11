"""Zugang zur Testseite: privat/öffentlich + Durchreiche-Port (ziele/testbetrieb-projektagenten.md E2).

Einzige Quelle der Heimnetz-Liste: nginx sperrt kein Netz mehr selbst, /api/project-preview/auth und /login
fragen bei jeder Anfrage hier (Einstellung wirkt sofort, ohne nginx-Neuschreiben).

- ``preview_access()``: Einstellung ``preview_public`` aus = "privat" (Standard), an = "öffentlich"
  (Till-Entscheidung 11.12.2026).
- ``preview_proxy_port()``: Port der Durchreiche aus HH_PREVIEW_PROXY_PORT (Installer-Variable, Standard 8445).
- ``is_home_address()``: Prüft, ob eine Client-Adresse im Heimnetz/Tailnet/lokal liegt (für den Status
  "Browserzugang möglich" – HH-04/T08: getrennt von "Dienst antwortet" = reiner TCP-Connect).
"""
from __future__ import annotations

import ipaddress

ACCESS_PRIVATE = "private"
ACCESS_PUBLIC = "public"
DEFAULT_ACCESS = ACCESS_PRIVATE

# Heimnetz, Tailscale (100.64/10, fd7a:115c:a1e0::/48), dieser Rechner.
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
    """Port der nginx-Durchreiche aus der Umgebung (Installer-Variable ``HH_PREVIEW_PROXY_PORT``, Standard 8445).
    Keine Admin-Einstellung: der Dienst kann nginx nicht neu schreiben, ein anderer Port bräuchte update.sh."""
    import os
    try:
        port = int(os.environ.get("HH_PREVIEW_PROXY_PORT", "8445"))
    except ValueError:
        return 8445
    return port if 1024 <= port <= 65535 else 8445


def browser_reachable(client_addr: str) -> bool:
    """Könnte EIN Browser mit dieser Adresse die Durchreiche erreichen? Öffentlich: immer ja. Privat: nur Heimnetz."""
    return True if preview_access() == ACCESS_PUBLIC else is_home_address(client_addr)
