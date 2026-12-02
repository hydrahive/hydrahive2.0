"""Server-Uhrzeit pro Nachricht (Task a06f3522).

Die Uhrzeit steht NICHT im System-Prompt (der Präfix muss byte-gleich bleiben, sonst bricht der Prompt-Cache).
Stattdessen bekommt jede neue User-Nachricht beim Speichern den Zeitstempel in ihre Metadaten (`zeit`); beim
Aufbau der Modell-Nachrichten hängt `to_anthropic_messages` ihn als kurzen Anhang an genau diese Nachricht.
Weil der Stempel einmal gespeichert wird, sieht jeder spätere Aufruf dieselben Bytes: ältere Nachrichten
ändern sich nie, nachträglich gibt es keine Neuberechnung. Nachrichten ohne `zeit` (Altbestand, Tool-Ergebnisse)
bleiben unverändert.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

META_KEY = "zeit"


def now_stamp(now: datetime | None = None) -> str:
    """z. B. `2026-12-02 14:31 CET` (Server-Zeit mit Zeitzone)."""
    n = (now or datetime.now()).astimezone()
    return n.strftime("%Y-%m-%d %H:%M %Z").strip()


def with_time_meta(metadata: dict | None, now: datetime | None = None) -> dict:
    """Kopie der Metadaten mit Zeitstempel."""
    return {**(metadata or {}), META_KEY: now_stamp(now)}


def append_stamp(content: Any, stamp: str) -> Any:
    """Hängt `[Zeit: …]` an Text bzw. als letzten Text-Block an eine Block-Liste."""
    tag = f"[Zeit: {stamp}]"
    if isinstance(content, str):
        return f"{content}\n\n{tag}"
    if isinstance(content, list):
        return [*content, {"type": "text", "text": f"\n\n{tag}"}]
    return content
