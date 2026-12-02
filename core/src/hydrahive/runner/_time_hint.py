"""Frist-Hinweis bei ~80 % der Laufzeit eines Hintergrund-Auftrags (Task f17deedd, Teil B).

Der Runner kann keine Eingabe in einen laufenden Lauf schieben. Der Hinweis
wandert deshalb einmalig an das nächste Tool-Ergebnis – es wird ohnehin
gespeichert und beim nächsten LLM-Aufruf gelesen. Der System-Prompt bleibt
unverändert (Prompt-Cache).

Der Handoff-Receiver meldet pro Lauf die Frist an (`open_window`), der Runner
fragt nach jeder Werkzeug-Runde (`apply_to_blocks`). Ohne Fenster (Chat,
Zeitplan) passiert nichts.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

HINT_FRACTION = 0.8
HINT_TEXT = "Zeit fast um: jetzt committen und Teilbericht schreiben."


@dataclass
class _Window:
    started: float
    timeout: float
    hinted: bool = False


_windows: dict[str, _Window] = {}


def open_window(session_id: str, timeout_seconds: float, *, started: float | None = None) -> _Window | None:
    """Frist dieses Laufs anmelden (jeder Lauf hat seine eigene Frist und sein eigenes „einmalig“).

    Läuft für die Session schon ein Fenster (zweiter Handoff auf eine laufende Session, der gleich
    mit „Session läuft bereits“ endet), bleibt es unangetastet: Rückgabe None. Der Aufrufer schließt
    nur, was er selbst geöffnet hat (`close_window(session_id, window)`)."""
    if session_id in _windows:
        return None
    w = _Window(started=time.monotonic() if started is None else started, timeout=float(timeout_seconds))
    _windows[session_id] = w
    return w


def close_window(session_id: str, window: _Window | None) -> None:
    """Schließt NUR das übergebene Fenster, und nur wenn es noch das eingetragene ist.
    `window=None` (nicht Besitzer) tut nichts."""
    if window is not None and _windows.get(session_id) is window:
        del _windows[session_id]


def reset_for_test() -> None:
    _windows.clear()


def take_hint(session_id: str) -> str | None:
    """Hinweistext, sobald 80 % der Frist verbraucht sind – genau einmal pro Lauf, sonst None."""
    w = _windows.get(session_id)
    if w is None or w.hinted or w.timeout <= 0:
        return None
    if time.monotonic() - w.started < HINT_FRACTION * w.timeout:
        return None
    w.hinted = True
    return HINT_TEXT


def apply_to_blocks(session_id: str, result_blocks: list[dict]) -> bool:
    """Hängt den Hinweis (falls fällig) an das letzte tool_result. Muss VOR dem Speichern laufen,
    damit er mitpersistiert wird. True, wenn angehängt."""
    if not result_blocks:
        return False
    hint = take_hint(session_id)
    if hint is None:
        return False
    last = result_blocks[-1]
    note = f"\n\n[Hinweis des Systems] {hint}"
    content = last.get("content")
    if isinstance(content, list):
        last["content"] = list(content) + [{"type": "text", "text": note.strip()}]
    else:
        last["content"] = f"{content or ''}{note}"
    return True
