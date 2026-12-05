"""Lehren und Recall-Treffer je Eingabe an der Nutzer-Nachricht (Review Dez. 2026, Auftrag 1).

Früher hingen sie am wechselnden System-Teil (compose → volatile). Der änderte sich damit bei jeder Eingabe; weil der
System-Prompt vor den Nachrichten steht, war danach auch der Nachrichten-Cache ungültig. Jetzt wie die Uhrzeit
(_message_time): einmal je Eingabe als Text in metadata der Nutzer-Nachricht (`kontext`) gespeichert, beim Aufbau der
Modell-Nachrichten (context.to_anthropic_messages) an genau diese Nachricht gehängt. Ältere Nachrichten und der
System-Text bleiben byte-gleich; der gespeicherte Nachrichtentext (Anzeige) bleibt ohne Anhang.
"""
from __future__ import annotations

from typing import Any

from hydrahive.runner._prompt_blocks import render_lessons_block, render_search_block

META_KEY = "kontext"
INTERNAL_META_KEYS = frozenset({META_KEY, "zeit"})   # vom Runner gesetzt, für das Modell sichtbar, nicht von außen
# Kopfzeile vor dem Anhang (Nachreview #890): er steht im Nutzer-Turn und darf nicht als Aussage des Nutzers gelten.
HEADER = "[Automatisch von HydraHive angefügt, nicht vom Nutzer geschrieben]"


def render(recall_search: list[dict] | None, lessons: list[dict] | None) -> str:
    """Text für den Anhang (beginnt mit Leerzeile) oder "" ohne Treffer/Lehren."""
    return (render_search_block(recall_search) if recall_search else "") + \
        (render_lessons_block(lessons) if lessons else "")


def append(content: Any, text: str) -> Any:
    """Hängt `text` an Text bzw. als letzten Text-Block an eine Block-Liste (Eingabe bleibt unverändert).
    Immer mit genau einer Leerzeile davor, damit der Anhang nie am Nutzertext klebt (Review #890), und mit der
    Kopfzeile HEADER direkt davor. Nur beim Aufbau der Modell-Nachrichten; gespeichert wird beides nicht."""
    if not text:
        return content
    text = f"\n\n{HEADER}\n" + text.lstrip("\n")
    if isinstance(content, str):
        return f"{content}{text}"
    if isinstance(content, list):
        return [*content, {"type": "text", "text": text}]
    return content
