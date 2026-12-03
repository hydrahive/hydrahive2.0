"""Blender (headless) installieren und entfernen — Karte „3D / Blender“ im System-Fenster.

Gleicher Weg wie Local Media: Die API schreibt nur eine Anfrage-Datei mit einem festen Wort
(„blender-install“ / „blender-uninstall“). Dieselbe Datei und derselbe root-Runner (installer/local-media-ctl.sh)
wie bei Local Media: so laufen Blender und ComfyUI nie gleichzeitig (Datei = Sperre). Aus der Oberfläche
gelangen weder Pfade noch Parameter in Shell-Code.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, status

from hydrahive.api.middleware.auth import require_admin
from hydrahive.api.middleware.errors import coded
from hydrahive.api.routes import system_local_media as _lm
from hydrahive.system.blender_status import get_status

router = APIRouter(prefix="/api/system/blender", tags=["system"], dependencies=[Depends(require_admin)])


@router.get("/status")
def blender_status() -> dict:
    pending = _lm._pending()
    return {**get_status(), "running": _lm._trigger().exists(), "running_action": pending}


@router.post("/install")
def install_blender() -> dict:
    current = get_status()
    if not current["can_install"]:
        raise coded(status.HTTP_409_CONFLICT, "blender_blocked",
                    reason=current["blocked_reason"] or "already_installed")
    return _lm._request("blender-install")


@router.post("/uninstall")
def uninstall_blender() -> dict:
    if not get_status()["can_uninstall"]:
        raise coded(status.HTTP_409_CONFLICT, "blender_not_installed")
    return _lm._request("blender-uninstall")


@router.get("/log")
def blender_log(tail: int = 300) -> dict:
    return _lm.local_media_log(tail)
