"""Ist AgentLink auf diesem System eingerichtet? Und wie ist der Zustand einzuordnen?

Review 29.11.2026, Welle 1, F2/F3. Tills Definition der Anzeige:
  „nicht installiert“ = Verbindung abgewiesen (ECONNREFUSED) **und** kein Dienst eingerichtet,
  „getrennt“          = eingerichtet, antwortet aber nicht,
  „Fehler“            = alles andere.

„Eingerichtet“ erkennen wir an einem dieser Anker:
  1. ``HH_AGENTLINK_URL`` ist ausdrücklich gesetzt (Umgebung oder GUI-Override). Der Linux-Installer
     (installer/modules/75-agentlink.sh) schreibt sie per systemd-Drop-in in die Umgebung des Dienstes.
  2. Das Drop-in selbst liegt da (/etc/systemd/system/hydrahive2.service.d/agentlink.conf). Deckt den Fall ab,
     dass der Dienst nach der Einrichtung noch nicht neu gestartet wurde.
  3. Die Backend-Datei ``agentlink/backend/main.py`` liegt unter ``HL_DIR`` (Default /opt/hydralink, per
     Umgebung überschreibbar). Linux und macOS klonen hydralink dorthin; ein leeres Verzeichnis genügt nicht.
     macOS setzt KEINE AgentLink-URL für den Kern und nutzt den Default 127.0.0.1:9000,
     eine reine Env-Prüfung wäre dort falsch.
"""
from __future__ import annotations

import errno
import os
import re
from pathlib import Path

HL_DIR_DEFAULT = "/opt/hydralink"
SYSTEMD_DROPIN = Path("/etc/systemd/system/hydrahive2.service.d/agentlink.conf")

CONNECTED = "connected"
NOT_INSTALLED = "not_installed"
DISCONNECTED = "disconnected"
ERROR = "error"

_ERRNO_IN_TEXT = re.compile(r"\[Errno (\d+)\]")


def _url_explicitly_set() -> bool:
    from hydrahive.settings.overrides import get_overrides
    if (get_overrides().get("agentlink_url") or "").strip():
        return True
    return bool(os.environ.get("HH_AGENTLINK_URL", "").strip())


def hl_dir() -> Path:
    return Path(os.environ.get("HL_DIR", "").strip() or HL_DIR_DEFAULT)


def service_installed() -> bool:
    """True, wenn ein AgentLink-Dienst auf diesem System eingerichtet ist (Linux oder macOS)."""
    if _url_explicitly_set():
        return True
    try:
        return SYSTEMD_DROPIN.is_file() or (hl_dir() / "agentlink/backend/main.py").is_file()
    except OSError:
        return False


def is_connection_refused(exc: BaseException | None) -> bool:
    """ECONNREFUSED irgendwo in der Ausnahme-Kette (httpx verpackt, asyncio fasst mehrere Adressen zusammen)."""
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, ConnectionRefusedError) or getattr(exc, "errno", None) == errno.ECONNREFUSED:
            return True
        # asyncio.create_connection bei mehreren Adressen (::1 und 127.0.0.1):
        # OSError("Multiple exceptions: [Errno 111] …, [Errno 111] …") ohne errno.
        text = str(exc)
        if text.startswith("Multiple exceptions"):
            codes = _ERRNO_IN_TEXT.findall(text)
            if codes and all(int(c) == errno.ECONNREFUSED for c in codes):
                return True
        exc = exc.__cause__ or exc.__context__
    return False


def classify(*, connected: bool, probe_error: BaseException | None, answered: bool,
             installed: bool | None = None) -> str:
    """Zustand für die Anzeige.

    connected:   WS steht oder das Backend hat mit 200 geantwortet.
    probe_error: Ausnahme der Erreichbarkeitsprüfung (None, wenn eine Antwort kam).
    answered:    Das Backend hat geantwortet (egal mit welchem Status).
    """
    if connected:
        return CONNECTED
    if installed is None:
        installed = service_installed()
    if not installed and probe_error is not None and is_connection_refused(probe_error):
        return NOT_INSTALLED
    if installed and not answered:
        return DISCONNECTED
    return ERROR
