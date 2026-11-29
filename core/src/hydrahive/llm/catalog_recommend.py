"""Empfohlene Chat-Modelle eines Anbieters, nur aus dem vorhandenen Katalog.

Erststart-Assistent (docs/specs/erststart-assistent.md, E4) und Modellstufen (Zieldokument erststart-modellstufen, S1/S2).
Grundlage ist der Katalog-Eintrag aus ``catalog.catalog_for_providers`` (Live-Liste, sonst ``STATIC_MODELS``,
angereichert mit ``METADATA``). Die gepflegten Stufen stehen allein in ``llm/model_tiers.py``.

1. Nur Textmodelle: Kategorie ``chat``/``code``/``reasoning``/``vision`` und, falls bekannt, Text-Ausgabe.
   Modelle, die laut Katalog keine Werkzeuge können (``tool_use is False``), fallen weg – Agenten brauchen sie.
2. Stufen: je Stufe gewinnt der erste verfügbare Eintrag aus ``model_tiers`` (ID oder Familien-Präfix ``…*``).
3. Ohne gepflegte (oder ohne verfügbare) Vorauswahl: das erste in ``METADATA`` gepflegte Modell, das kein
   Variantenname ist und nicht die starke Stufe – in Katalog-Reihenfolge. Das Kontextfenster zählt nicht.
4. ``candidates`` (für „Alle Modelle“): Varianten (``:batch``, ``multi-agent``, ``auto``/``auto-*``, ``pareto-*``,
   Router ``free``) ans Ende, gepflegte vor unbekannten, belegte Werkzeuge vor unklaren, sonst Katalog-Reihenfolge.
"""
from __future__ import annotations

import re
from typing import Any

from hydrahive.llm.model_tiers import TIER_NAMES, tiers_for

_TEXT_CATEGORIES = frozenset({"chat", "code", "reasoning", "vision"})

# Letztes Segment der ID (nach dem letzten „/“). Router und Sonderformen, die nie vorne stehen sollen.
_VARIANT = re.compile(r"(^|[-:.])(batch|multi-agent)($|[-:.])|^auto($|-)|^pareto-|^free$", re.IGNORECASE)


def _usable(model: dict[str, Any]) -> bool:
    if model.get("category") not in _TEXT_CATEGORIES:
        return False
    if model.get("tool_use") is False:
        return False
    out = model.get("output_modalities") or []
    return not out or "text" in out


def is_variant(model_id: str) -> bool:
    """Varianten- bzw. Router-Name (z. B. ``…:batch``, ``…-multi-agent``, ``openrouter/auto``, ``pareto-…``)."""
    return bool(_VARIANT.search(model_id.rsplit("/", 1)[-1]))


def _usable_models(provider_entry: dict[str, Any]) -> list[dict[str, Any]]:
    return [m for m in provider_entry.get("models") or [] if m.get("id") and _usable(m)]


def rank_chat_models(provider_entry: dict[str, Any]) -> list[str]:
    """Alle passenden Modell-IDs eines Katalog-Anbieters für „Alle Modelle“; Varianten stehen hinten."""
    models = _usable_models(provider_entry)
    order = {id(m): i for i, m in enumerate(models)}
    models.sort(key=lambda m: (
        is_variant(str(m["id"])),
        bool(m.get("unknown")),
        m.get("tool_use") is not True,
        order[id(m)],
    ))
    return [str(m["id"]) for m in models]


def _pick(entries: tuple[str, ...], ids: list[str]) -> str | None:
    """Erster verfügbarer Eintrag: exakte ID, oder bei ``…*`` das erste passende Nicht-Varianten-Modell."""
    available = set(ids)
    for entry in entries:
        if entry.endswith("*"):
            prefix = entry[:-1]
            hit = next((i for i in ids if i.startswith(prefix) and not is_variant(i)), None)
            if hit:
                return hit
        elif entry in available:
            return entry
    return None


def chat_model_tiers(provider_id: str, provider_entry: dict[str, Any]) -> dict[str, str | None]:
    """Stufen ``recommended``/``budget``/``strong`` für einen Anbieter. Fehlende Stufen sind ``None``.

    ``recommended`` ist immer gesetzt, wenn der Katalog überhaupt ein passendes Modell kennt. ``budget``/``strong``
    werden ``None``, wenn sie dasselbe Modell wie ``recommended`` wären (keine doppelte Karte).
    """
    models = _usable_models(provider_entry)
    ids = [str(m["id"]) for m in models]
    pinned = tiers_for(provider_id)
    tiers: dict[str, str | None] = {name: _pick(pinned.get(name, ()), ids) for name in TIER_NAMES}
    if tiers["recommended"] is None:
        tiers["recommended"] = _fallback(models, avoid=tiers["strong"])
    for name in ("budget", "strong"):
        if tiers[name] == tiers["recommended"]:
            tiers[name] = None
    return tiers


def _fallback(models: list[dict[str, Any]], avoid: str | None) -> str | None:
    """Erstes gepflegtes Nicht-Varianten-Modell (Katalog-Reihenfolge), möglichst nicht die starke Stufe."""
    def first(pool: list[dict[str, Any]]) -> str | None:
        return next((str(m["id"]) for m in pool if str(m["id"]) != avoid), None) or (
            str(pool[0]["id"]) if pool else None)
    plain = [m for m in models if not is_variant(str(m["id"]))]
    known = [m for m in plain if not m.get("unknown")]
    return first(known) or first(plain) or first(models)


def recommend_chat_model(provider_entry: dict[str, Any], provider_id: str = "") -> str | None:
    """Vorausgewähltes Chat-Modell (Stufe ``recommended``) oder ``None``."""
    return chat_model_tiers(provider_id, provider_entry)["recommended"]
