"""Modellstufen je Anbieter für den Erststart-Assistenten (Zieldokument erststart-modellstufen, S1).

Die einzige Pflegestelle für die drei Karten in Schritt 3: ``recommended`` (ausgewogen, vorausgewählt),
``budget`` (günstig) und ``strong`` (stark, teuer). Jede Stufe ist eine geordnete Liste bevorzugter Einträge; der erste,
der im Katalog des Anbieters verfügbar ist, gewinnt (Muster wie ``agents/templates/_defaults._FAMILY``).

Ein Eintrag ist entweder eine **Modell-ID** oder ein **Familien-Präfix** mit ``*`` am Ende (z. B.
``openrouter/anthropic/claude-sonnet*``): dann gewinnt das erste passende Modell der Live-Liste des Anbieters, das
kein Variantenname ist. So steht hier keine erfundene ID.

Regeln (Zieldokument): Jede ID steht in ``STATIC_MODELS``, ``METADATA`` oder ``_FAMILY``. Anthropic und ChatGPT/Codex
nutzen die vorhandenen ``_FAMILY``-Einträge. Fehlt eine belastbare Angabe, bleibt die Stufe leer (``()``) – die Karte
erscheint dann nicht. Günstig/teuer stützt sich auf ``llm/_pricing.py`` bzw. die dort zitierten Anbieter-Preise.
"""
from __future__ import annotations

from hydrahive.agents.templates._defaults import _FAMILY

TIER_NAMES: tuple[str, ...] = ("recommended", "budget", "strong")

TIERS: dict[str, dict[str, tuple[str, ...]]] = {
    # Sonnet ausgewogen (auch Buddy/Assistant in _ROLES), Haiku günstig, Opus teuer (_pricing._ANTHROPIC).
    "anthropic": {
        "recommended": _FAMILY["sonnet"],
        "budget": ("claude-haiku-4-5", "claude-3-5-haiku-20241022"),
        "strong": _FAMILY["opus"],
    },
    # ChatGPT-Abo: Familie „chatgpt“ aus _FAMILY; günstig = die „mini“-Modelle aus STATIC_MODELS.
    # Stark bleibt leer: Abo ohne Preis je Token, und im Repo gibt es keine Rangangabe zwischen astra/sol/terra.
    "openai-codex": {
        "recommended": _FAMILY["chatgpt"],
        "budget": ("openai-codex/gpt-5.4-mini", "openai-codex/gpt-5.1-codex-mini"),
        "strong": (),
    },
    # METADATA + _pricing._OPENAI: gpt-5 ist das teuerste (nie vorauswählen), gpt-4o-mini das günstigste.
    "openai": {
        "recommended": ("openai/gpt-5-mini", "openai/gpt-4o"),
        "budget": ("openai/gpt-4o-mini",),
        "strong": ("openai/gpt-5",),
    },
    # OpenRouter: Live-Liste mit Hunderten Modellen. Sonnet/Opus als Familien-Präfix (ID kommt aus der Live-Liste),
    # günstig = das freie MiniMax M3 aus _FAMILY["minimax"].
    "openrouter": {
        "recommended": ("openrouter/anthropic/claude-sonnet*",),
        "budget": ("openrouter/minimax/minimax-m3:free",),
        "strong": ("openrouter/anthropic/claude-opus*",),
    },
    # _FAMILY["minimax"] (Notfall-Familie aller Templates), M3 doppelt so teuer wie M3.1-Flash (_pricing._MINIMAX).
    # Günstig bleibt leer: M3.1-Flash ist schon das günstigste Modell mit Preis; M2.x hat keine veröffentlichten Preise.
    "minimax": {
        "recommended": tuple(m for m in _FAMILY["minimax"] if not m.startswith("openrouter/")),
        "budget": (),
        "strong": ("MiniMax-M3",),
    },
    # STATIC_MODELS (offizielle Namen, docs/specs/deepseek-provider.md): Flash als Vorauswahl, Pro als starke Stufe.
    # Günstig bleibt leer: es gibt nur zwei Modelle, Flash ist schon die Vorauswahl.
    "deepseek": {
        "recommended": ("deepseek/deepseek-flash",),
        "budget": (),
        "strong": ("deepseek/deepseek-v4-pro",),
    },
}


def tiers_for(provider_id: str) -> dict[str, tuple[str, ...]]:
    """Gepflegte Stufen eines Anbieters; leer, wenn keine gepflegt sind."""
    return TIERS.get(provider_id, {})
