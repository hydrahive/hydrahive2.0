"""Lokale Bild-/Videogenerierung (ComfyUI) installieren und entfernen.

Muster wie Voice/Bridge: Die API schreibt nur eine Anfrage-Datei mit einem
festen Wort ("install", "uninstall" oder "model:<id>" aus dem festen
Katalog). hydrahive2-local-media.timer prüft sie, hydrahive2-local-media.service führt als root
installer/local-media-ctl.sh aus und schreibt nach
/var/log/hydrahive2-local-media.log. Aus der GUI gelangen weder Pfade noch
Parameter in Shell-Code.
"""
from __future__ import annotations

import os
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Body, Depends, status

from hydrahive.api.middleware.auth import require_admin
from hydrahive.api.middleware.errors import coded
from hydrahive.settings import settings
from hydrahive.system.local_media_models import find_model, is_present, load_catalog, public_view
from hydrahive.system.local_media_status import get_status

router = APIRouter(
    prefix="/api/system/local-media",
    tags=["system"],
    dependencies=[Depends(require_admin)],
)

MAX_LOG_LINES = 1000
# Farbcodes der Installer-Skripte (log/warn/err färben ihre Ausgabe).
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


# Pfade erst beim Aufruf auflösen, nicht beim Import: settings.data_dir ist
# eine cached_property, ein früher Zugriff würde den Wert festschreiben, bevor
# Tests oder der Dienst HH_DATA_DIR gesetzt haben.
def _trigger() -> Path:
    return settings.data_dir / ".local_media_request"


def _log_path() -> Path:
    return settings.local_media_log


def _request(action: str) -> dict:
    """Anfrage atomar ablegen: erst vollständig in eine Temp-Datei, dann per
    os.link an den Anfrage-Namen. os.link scheitert, wenn dort schon etwas liegt;
    so gewinnt bei gleichzeitigen Klicks genau einer (der andere bekommt 409), und
    der root-Dienst sieht nie eine halb geschriebene Datei."""
    trigger = _trigger()
    if trigger.exists() or trigger.is_symlink():
        raise coded(status.HTTP_409_CONFLICT, "local_media_busy")
    trigger.parent.mkdir(parents=True, exist_ok=True)
    tmp = trigger.with_name(f"{trigger.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(action)
        try:
            os.link(tmp, trigger)
        except FileExistsError:
            raise coded(status.HTTP_409_CONFLICT, "local_media_busy") from None
    finally:
        tmp.unlink(missing_ok=True)
    return {"started": True}


@router.get("/status")
def local_media_status() -> dict:
    return {**get_status(), "running": _trigger().exists(), "running_action": _pending()}


@router.post("/install")
def install_local_media() -> dict:
    current = get_status()
    if not current["can_install"]:
        raise coded(
            status.HTTP_409_CONFLICT, "local_media_blocked",
            reason=current["blocked_reason"] or "already_installed",
        )
    return _request("install")


@router.post("/uninstall")
def uninstall_local_media() -> dict:
    if not get_status()["can_uninstall"]:
        raise coded(status.HTTP_409_CONFLICT, "local_media_not_installed")
    return _request("uninstall")


def _pending() -> str:
    try:
        return _trigger().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


@router.get("/models")
def local_media_models() -> dict:
    pending = _pending()
    return {"models": [
        public_view(m, loading=pending == f"model:{m['id']}") for m in load_catalog()
    ]}


@router.post("/models/{model_id}/install")
def install_local_media_model(model_id: str, body: dict | None = Body(None)) -> dict:
    """Ein Katalog-Modell laden — nur mit exakter Größen- und Lizenzbestätigung.

    In die Anfrage-Datei gelangt ausschließlich "model:<id>" mit einer id, die
    im festen Katalog steht. URL, Ziel und Prüfsumme liest der root-Dienst
    selbst aus dem Katalog.
    """
    model = find_model(model_id)
    if model is None:
        raise coded(status.HTTP_404_NOT_FOUND, "local_media_model_unknown")
    body = body if isinstance(body, dict) else {}
    size = body.get("confirm_size_bytes")
    if body.get("accept_license") is not True:
        raise coded(status.HTTP_400_BAD_REQUEST, "local_media_license_not_accepted")
    if isinstance(size, bool) or size != model["size_bytes"]:
        raise coded(status.HTTP_400_BAD_REQUEST, "local_media_size_not_confirmed",
                    size_bytes=model["size_bytes"])
    if not get_status()["installed"]:
        raise coded(status.HTTP_409_CONFLICT, "local_media_not_installed")
    if is_present(model):
        raise coded(status.HTTP_409_CONFLICT, "local_media_model_present")
    return _request(f"model:{model['id']}")


@router.get("/log")
def local_media_log(tail: int = 300) -> dict:
    log_path = _log_path()
    if not log_path.exists():
        return {"exists": False, "lines": []}
    try:
        text = _ANSI.sub("", log_path.read_text(encoding="utf-8", errors="replace"))
        lines = text.splitlines(keepends=True)
    except OSError as e:
        return {"exists": True, "lines": [], "error": str(e)}
    return {"exists": True, "lines": lines[-max(1, min(tail, MAX_LOG_LINES)):]}
