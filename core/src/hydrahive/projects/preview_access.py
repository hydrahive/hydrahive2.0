"""Zugang zur Testseite: privat/öffentlich + Durchreiche-Port (ziele/testbetrieb-projektagenten.md E2).

Netz-Entscheidung der Testseite (Security-Review #904 B1): nginx kennt die festen Heimnetz-Bereiche (``geo``, gleiche
Liste wie ``HOME_NETS`` – ein Test vergleicht beide) und setzt für /auth und /login die Kopfzeile
``X-HH-Preview-Home: 1|0`` (überschreibend). Das Backend entscheidet daraus mit der LIVE-Einstellung
(``gate_allows``) – so wirkt der Schalter sofort und es geht auch, wenn das Backend nicht auf 127.0.0.1 lauscht
(dann sähe es als Absender nur nginx). Fehlt die Kopfzeile: nicht Heimnetz (fail-closed).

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

# Heimnetz, Tailscale (100.64/10, fd7a:115c:a1e0::/48), dieser Rechner. GLEICH HH_PREVIEW_HOME_NETS im nginx-Skript.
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


HOME_HEADER = "x-hh-preview-home"


def gate_allows(home_header: str | None, direct_peer: str) -> bool:
    """Darf diese Anfrage (über die nginx-Durchreiche) zur Testseite? Öffentlich: ja. Privat: nur wenn nginx
    ``X-HH-Preview-Home: 1`` gesetzt hat UND der direkte Absender selbst Loopback/Heimnetz ist (also nginx auf diesem
    Rechner/im LAN – wer das Backend direkt aus dem Internet erreicht, kann die Kopfzeile nicht fälschen)."""
    if preview_access() == ACCESS_PUBLIC:
        return True
    return (home_header or "").strip() == "1" and is_home_address(direct_peer)


def browser_reachable(client_addr: str) -> bool:
    """Könnte EIN Browser mit dieser Adresse die Durchreiche erreichen? Öffentlich: immer ja. Privat: nur Heimnetz."""
    return True if preview_access() == ACCESS_PUBLIC else is_home_address(client_addr)
