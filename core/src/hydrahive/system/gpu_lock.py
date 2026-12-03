"""Eine GPU, mehrere Verbraucher: ComfyUI (Bild/Video) und Blender (Cycles) teilen sich den Grafikspeicher.

Gleichzeitig laufen beide nicht (Speicherfehler). Wer zuerst kommt, hält die GPU; der andere wartet.
Blender prüft zusätzlich die ComfyUI-Warteschlange selbst, damit auch Jobs aus der ComfyUI-Oberfläche oder von
anderen Programmen zählen. Entscheidung Till 30.11.2026: „ja“ (Render wartet, solange ein ComfyUI-Job läuft).

Reiner Speicher im Prozess, ohne Datei: Ein Neustart des Dienstes gibt die GPU frei. Kein asyncio.Lock, denn der
bindet sich an eine Ereignisschleife und bricht in Tests mit mehreren Schleifen.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import httpx

logger = logging.getLogger(__name__)

POLL_S = 0.5
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

_holder: str | None = None


class GpuBusy(RuntimeError):
    """Die GPU wurde innerhalb der Wartezeit nicht frei."""


def holder() -> str | None:
    return _holder


def is_local_provider(provider: dict) -> bool:
    """Nur ein ComfyUI auf diesem Rechner belegt DIESE GPU (ein entfernter Arbeitsplatz hat eine eigene)."""
    host = urlparse(str(provider.get("api_base") or "")).hostname or ""
    return host in LOCAL_HOSTS


async def comfyui_busy() -> bool:
    """Läuft oder wartet im lokalen ComfyUI ein Job? Nicht erreichbar zählt als „frei“."""
    from hydrahive.llm._config import load_config
    try:
        backends = [b for b in (load_config().get("media_backends") or [])
                    if b.get("type") == "comfyui" and is_local_provider(b)]
    except Exception:  # noqa: BLE001 – kaputte Konfiguration darf einen Render nicht verhindern
        logger.warning("GPU-Sperre: Medien-Konfiguration nicht lesbar", exc_info=True)
        return False
    for backend in backends:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                data = (await client.get(str(backend["api_base"]).rstrip("/") + "/queue")).json()
        except (httpx.HTTPError, ValueError):
            continue
        if data.get("queue_running") or data.get("queue_pending"):
            return True
    return False


@asynccontextmanager
async def lease(owner: str, *, max_wait_s: float = 900.0, extra_busy: Callable[[], Awaitable[bool]] | None = None):
    """GPU für ``owner`` reservieren; wartet höchstens ``max_wait_s``, sonst :class:`GpuBusy`."""
    global _holder
    deadline = time.monotonic() + max_wait_s
    while True:
        busy_elsewhere = bool(extra_busy and await extra_busy())
        # Zwischen Prüfung und Eintragen steht kein await: In der Ereignisschleife ist das unteilbar.
        if _holder is None and not busy_elsewhere:
            _holder = owner
            break
        if time.monotonic() >= deadline:
            raise GpuBusy(_holder or "extern")
        await asyncio.sleep(POLL_S)
    try:
        yield
    finally:
        _holder = None
