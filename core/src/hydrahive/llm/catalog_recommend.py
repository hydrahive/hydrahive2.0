"""Empfohlenes Chat-Modell eines Anbieters, nur aus dem vorhandenen Katalog (docs/specs/erststart-assistent.md E4).

Keine eigene Modellliste: Grundlage ist der Katalog-Eintrag aus ``catalog.catalog_for_providers`` (Live-Liste des
Anbieters, sonst ``STATIC_MODELS``, angereichert mit ``METADATA``). Die Reihenfolge der Kriterien:

1. Nur Textmodelle: Kategorie ``chat``/``code``/``reasoning``/``vision`` und, falls bekannt, Text-Ausgabe.
   Modelle, die laut Katalog keine Werkzeuge können (``tool_use is False``), fallen weg – Agenten brauchen sie.
2. In ``METADATA`` gepflegte Modelle vor unbekannten (gepflegt = von uns geprüft).
3. Werkzeuge belegt (``tool_use is True``) vor unbekannt.
4. Größeres Kontextfenster zuerst.
5. Sonst die Reihenfolge des Katalogs (Anbieter liefern neue Modelle meist zuerst, ``STATIC_MODELS`` ebenso).
"""
from __future__ import annotations

from typing import Any

_TEXT_CATEGORIES = frozenset({"chat", "code", "reasoning", "vision"})


def _usable(model: dict[str, Any]) -> bool:
    if model.get("category") not in _TEXT_CATEGORIES:
        return False
    if model.get("tool_use") is False:
        return False
    out = model.get("output_modalities") or []
    return not out or "text" in out


def rank_chat_models(provider_entry: dict[str, Any]) -> list[str]:
    """Modell-IDs eines Katalog-Anbieters, bestes zuerst. Leere Liste, wenn kein passendes Modell bekannt ist."""
    models = [m for m in provider_entry.get("models") or [] if m.get("id") and _usable(m)]
    order = {id(m): i for i, m in enumerate(models)}
    models.sort(key=lambda m: (
        bool(m.get("unknown")),
        m.get("tool_use") is not True,
        -(m.get("context_window") or 0),
        order[id(m)],
    ))
    return [str(m["id"]) for m in models]


def recommend_chat_model(provider_entry: dict[str, Any]) -> str | None:
    """Bestes Chat-Modell eines Katalog-Anbieters oder ``None``."""
    ranked = rank_chat_models(provider_entry)
    return ranked[0] if ranked else None
