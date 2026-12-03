"""Status des optionalen Blender (headless) — Karte „3D / Blender“ im System-Fenster.

Blender kommt wie Local Media per Knopf (Entscheidung Till 30.11.2026), nicht automatisch. Installiert gilt es erst,
wenn der Marker ``blender.enabled`` liegt UND ``<blender_dir>/current/blender`` ausführbar ist. Die Sperre gilt hart:
ohne NVIDIA-GPU, mit zu wenig Grafikspeicher (Standard 5 GB, Entscheidung Till) oder zu wenig Platz ist der Knopf
gesperrt und die API lehnt ab. Dieselben Grenzen prüft installer/modules/73-blender.sh noch einmal selbst.
"""
from __future__ import annotations

import os
from pathlib import Path

from hydrahive.settings import settings
from hydrahive.system.local_media_status import _free_bytes, _query_gpus

MARKER_NAME = "blender.enabled"
DEFAULT_MIN_VRAM_MIB = 5_000
# ~380 MB Archiv + ~1,1 GB entpackt, dazu Reserve für Renderdateien.
MIN_FREE_BYTES = 6 * 1024**3
DOWNLOAD_BYTES = 380 * 1024**2
INSTALLED_BYTES = 1100 * 1024**2


def blender_dir() -> Path:
    return settings.blender_dir


def blender_exe() -> Path:
    return blender_dir() / "current" / "blender"


def min_vram_mib() -> int:
    try:
        value = int(os.environ.get("HH_BLENDER_MIN_VRAM_MIB", DEFAULT_MIN_VRAM_MIB))
    except ValueError:
        return DEFAULT_MIN_VRAM_MIB
    return value if value > 0 else DEFAULT_MIN_VRAM_MIB


def is_installed() -> bool:
    return (settings.config_dir / MARKER_NAME).exists() and os.access(blender_exe(), os.X_OK)


def get_status() -> dict:
    installed = is_installed()
    gpus = _query_gpus()
    best = max(gpus, key=lambda g: g[1]) if gpus else None
    free = _free_bytes(blender_dir())
    needed = min_vram_mib()

    reason: str | None = None
    if best is None:
        reason = "no_gpu"
    elif best[1] < needed:
        reason = "vram_too_small"
    elif free < MIN_FREE_BYTES:
        reason = "disk_too_small"

    return {
        "installed": installed,
        "can_install": not installed and reason is None,
        "can_uninstall": installed or (settings.config_dir / MARKER_NAME).exists(),
        "blocked_reason": reason,
        "gpu": {"name": best[0], "vram_mib": best[1]} if best else None,
        "min_vram_mib": needed,
        "free_bytes": free,
        "min_free_bytes": MIN_FREE_BYTES,
        "download_bytes": DOWNLOAD_BYTES,
        "installed_bytes": INSTALLED_BYTES,
    }
