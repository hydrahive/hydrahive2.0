"""System-Prompt-Komposition für den Runner.

Entry-Point: `compose()` — eine Funktion für den gesamten System-Prompt-Bau.
Sektions-Builder als private Funktionen daneben.

Warum stable vs. volatile getrennt:
  stable  — unveränderlich pro Agent/Session: Cache-fähig (Anthropic prüft
             den gesamten System-Block byteweise, kein cache_control nötig)
  volatile — ändert sich täglich (Datum): Cache bricht nur um Mitternacht
             statt jede Minute wenn Uhrzeit enthalten wäre (Issue #141)
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from hydrahive.runner._working_style import working_style


def compose(
    base: str,
    *,
    extra_system: str | None,
    workspace: Path,
    summary: str | None,
    skills: list | None,
    longterm_memory: bool,
    tool_schemas: list[dict],
    allowed_tools: list[str],
    recall_cards: list[dict] | None = None,
    recall_search: list[dict] | None = None,
    lessons: list[dict] | None = None,
    agent: dict | None = None,
    catalog_block: str | None = None,
    hint_tools: list[str] | None = None,
) -> tuple[str, str, str | None]:
    """Setzt stable-, volatile- und summary-System-Prompts zusammen.

    Side effects: wenn longterm_memory=True werden tool_schemas und
    allowed_tools um die Datamining-Tools erweitert (in-place).

    Returns: (stable_system, volatile_system, summary_system | None)
    """
    stable = _stable_section(base, extra_system=extra_system, workspace=workspace, skills=skills)
    if catalog_block:
        # tool_mode catalog: statt der vollen Skill-Tabelle Kategorien-Zeilen und angeheftete Skills (einmal je Lauf, E4)
        stable += f"\n\n{catalog_block}"
    if longterm_memory:
        stable = _inject_longterm_memory(stable, tool_schemas, allowed_tools)
    # catalog-Modus: Hinweise nur für die GEZEIGTEN Tools (Review #785) – sonst nennt der Prompt Tools, die nicht im Schema
    # stehen, und frisst die Ersparnis (Buddy: 29 Hinweise ≈ 2.300 Tokens). classic: hint_tools=None → wie bisher.
    stable += _tool_prompt_hints(hint_tools if hint_tools is not None else allowed_tools)
    style = working_style(agent)          # Plan E6 T3: je Rolle fest, daher im stabilen Teil
    if style:
        stable += f"\n\n{style}"
    if recall_cards:
        stable += render_cards_block(recall_cards)
    volatile = _volatile_section()
    if recall_search:
        volatile += render_search_block(recall_search)
    if lessons:
        volatile += render_lessons_block(lessons)
    summary_block = f"[Bisherige Zusammenfassung]\n{summary}" if summary else None
    return stable, volatile, summary_block


# ── private section builders ──────────────────────────────────────────────────

def _instance_sentence() -> str:
    """Satz aus docs/specs/instance-identity.md (Etappe 1): macht für den Agenten sichtbar, auf welchem
    HydraHive-Server er läuft — bei mehreren gekoppelten Servern (server-peering.md) sonst nicht unterscheidbar."""
    from hydrahive.settings import settings

    return f"Du läufst auf dem HydraHive-Server `{settings.instance_name}` (Host `{settings.hostname}`)."


def _stable_section(
    base: str,
    *,
    extra_system: str | None,
    workspace: Path,
    skills: list | None,
) -> str:
    parts = [base]
    if extra_system:
        parts = [extra_system, base]
    stable = "\n\n".join(parts)
    stable = f"{stable}\n\n{_instance_sentence()}\n\nWorkspace: {workspace}"
    if skills:
        rows = "\n".join(
            f"| `{s.name}` | {s.when_to_use or s.description} |"
            for s in skills
        )
        stable += (
            "\n\n## Skills\n"
            "Lade einen Skill mit `load_skill(name)`, wenn er zur Aufgabe passt.\n\n"
            "| Skill | Wann nutzen |\n"
            "|-------|-------------|\n"
            f"{rows}"
        )
    return stable


def _volatile_section() -> str:
    now = datetime.now().astimezone()
    return (
        f"Datum (Server): {now.strftime('%Y-%m-%d')} ({now.strftime('%A')}). "
        "Verwende dieses Datum als Referenz, NICHT dein Trainings-Cutoff."
    )


_LONGTERM_MEMORY_HINT = (
    "\n\nLangzeitgedächtnis: für Fragen die konkret auf Vergangenes verweisen, "
    "stehen `datamining_*`-Tools zur Verfügung. Bei generischen Fragen ohne "
    "klaren Vergangenheits-Bezug direkt aus dem Kontext antworten — keine "
    "spekulativen Suchen."
)


def _tool_prompt_hints(allowed_tools: list[str]) -> str:
    """Hängt den prompt_hint jedes erlaubten Tools an, das einen hat.
    Lazy-Import von REGISTRY vermeidet Import-Zyklen (runner ↔ tools)."""
    from hydrahive.tools import REGISTRY
    out = ""
    for name in allowed_tools:
        tool = REGISTRY.get(name)
        if tool and tool.prompt_hint:
            out += tool.prompt_hint
    return out


def _inject_longterm_memory(
    stable: str,
    tool_schemas: list[dict],
    allowed_tools: list[str],
) -> str:
    """Erweitert stable-Prompt + tool_schemas + allowed_tools um Datamining-Tools."""
    from hydrahive.llm._config import load_config
    from hydrahive.tools.datamining import (
        TOOL_SEARCH, TOOL_SEMANTIC, TOOL_TIMELINE, TOOL_TODAY,
    )

    embed_model = load_config().get("embed_model", "").strip()
    available = [TOOL_SEARCH, TOOL_TODAY, TOOL_TIMELINE]
    if embed_model:
        available.append(TOOL_SEMANTIC)

    existing = {s["name"] for s in tool_schemas}
    for tool in available:
        if tool.name not in existing:
            tool_schemas.append({"name": tool.name, "description": tool.description, "input_schema": tool.schema})
        if tool.name not in allowed_tools:
            allowed_tools.append(tool.name)

    return stable + _LONGTERM_MEMORY_HINT


# Recall-/Lehren-Blöcke liegen in _prompt_blocks.py (Größe); Namen bleiben hier importierbar.
from hydrahive.runner._prompt_blocks import (  # noqa: E402
    render_cards_block,
    render_lessons_block,
    render_search_block,
)

__all__ = ["compose", "render_cards_block", "render_lessons_block", "render_search_block"]
