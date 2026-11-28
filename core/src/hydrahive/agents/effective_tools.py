"""Eine einzige Stelle für die wirksamen Tools eines Agenten (docs/specs/tool-skill-katalog.md S6, Katalog Etappe 1).

Alle Prüfer rechnen hier: der Runner (Tool-Liste und ``allowed_tools``), die Gedächtnis-Einstufung (``_mirror_scope``,
``agent_knowledge``) und später ``run_tool``. So kann kein Weg an einer Stufe vorbeilaufen.

Feste Reihenfolge (S6):
    Config ∪ Pool ∪ Grundausstattung (nur Buddy/Projekt)  →  Kategorien auflösen
    →  ``scope_tools`` (Projekt, Container-Allowlist)  →  ``access_filter_tools`` (Besitzer)

Der Katalog ist nur eine Suchhilfe und erweitert nie ein Recht: Was hier nicht herauskommt, darf der Agent nicht.
In dieser Etappe ist ``pool`` immer ``None``; der Pool (Aufgabe 6) hängt sich später an genau dieser Stelle ein.
Kategorien löst ``catalog/categories.py`` auf. MCP-Server bleiben im Runner wie bisher daneben.
"""
from __future__ import annotations


def resolve_categories(names: list[str]) -> list[str]:
    """Ersetzt ``kategorie:<name>`` durch bestätigte Tool-Namen (catalog/categories.py, Spec S2)."""
    from hydrahive.catalog.categories import resolve_categories as _resolve
    return _resolve(list(names))


def _union(config_tools: list[str] | None, pool: list[str] | None, base: list[str] | None = None) -> list[str]:
    """Config zuerst, dann Pool, dann Grundausstattung; Duplikate raus, Reihenfolge stabil."""
    return list(dict.fromkeys([*(config_tools or []), *(pool or []), *(base or [])]))


def base_tools_for(agent: dict) -> list[str]:
    """Grundausstattung (``areas.BASE_TOOLS``) für Buddy und Projekt-Agenten – automatisch, ohne Schalter.

    Tills Entscheidung 28.11.2026 (Task ac6639d6): Buddy und Projekt-Agent bekommen sie, Spezialisten nicht
    (die erhalten nur, was ihr Auftrag braucht). Die Katalog-Werkzeuge kommen im catalog-Modus ohnehin dazu
    (runner/_catalog_mode.py).
    Feste, sortierte Reihenfolge: gleiche Tool-Liste in jedem Lauf (Prompt-Cache).
    """
    if not (agent.get("is_buddy") or agent.get("type") == "project"):
        return []
    from hydrahive.agents.areas import BASE_TOOLS
    from hydrahive.catalog import CATALOG_TOOLS
    return sorted(BASE_TOOLS - CATALOG_TOOLS)


def effective_tool_names(agent: dict, *, username: str, project: dict | None,
                         pool: list[str] | None = None) -> list[str]:
    """Wirksame lokale Tool-Namen eines Agenten in einem Lauf (ohne MCP; die liefert der Runner daneben)."""
    from hydrahive.access.tool_filter import filter_tools as access_filter_tools
    from hydrahive.runner._project_tool_scope import scope_tools

    names = resolve_categories(_union(agent.get("tools"), pool, base_tools_for(agent)))
    # scope_tools kennt auch MCP-Server; hier gehen keine mit, sie bleiben Sache des Runners.
    scoped, _ = scope_tools(project, names, [])
    return access_filter_tools(username, scoped)


def possible_tool_names(agent: dict) -> set[str]:
    """Config ∪ Pool des Agenten OHNE Projekt- und Besitzer-Filter.

    Für die Gedächtnis-Einstufung (D4): Der Agent wird nach dem beurteilt, was er bekommen KÖNNTE, nicht nach dem,
    was in diesem Lauf gerade durch den Filter kommt. Das ist die strengere Richtung.
    """
    # EINE Quelle für den Pool: agents/tool_pools.py (Tabellen aus Migration 068). Das Config-Feld ``tool_pool`` gibt es nicht
    # mehr, die Agenten-API lehnt es ab. Ohne Schnitte (capped=False): beurteilt wird, was der Agent bekommen KÖNNTE.
    from hydrahive.agents.tool_pools import tool_pool_for
    return set(resolve_categories(_union(agent.get("tools"), tool_pool_for(agent, None, capped=False),
                                         base_tools_for(agent))))
