"""Pro-User Buddy-Agent. Auto-erstellt beim ersten Aufruf der Buddy-Page.

Buddy ist ein normaler Master-Agent mit Marker `is_buddy=True` im Config.
Eine fortlaufende Lifetime-Session pro Buddy — Auto-Compaction kümmert
sich um Context-Window.
"""
from __future__ import annotations

import logging

from hydrahive.agents import config as agent_config
from hydrahive.buddy._characters import pick_character as _pick_character
from hydrahive.db import sessions as sessions_db
from hydrahive.llm._config import load_config

logger = logging.getLogger(__name__)


class BuddyNoModel(LookupError):
    """Kein Sprachmodell eingerichtet: Buddy wird nicht mit einem geratenen Modell angelegt.

    Früher fiel die Anlage auf ein festes ``claude-sonnet-4-6`` zurück. Der Buddy blieb dann auf diesem Modell
    stehen, auch wenn der Admin später einen anderen Anbieter einrichtete (docs/specs/erststart-assistent.md E3).
    """


_TONE_DESC = {
    "locker": "locker, ehrlich, direkt — keine 'gerne helfe ich dir'-Floskeln, kein Schleimen",
    "professionell": "professionell und präzise, aber nicht steif oder förmlich",
    "knapp": "extrem kurz und auf den Punkt — keine langen Erklärungen, nur das Wesentliche",
}
_LANG_DESC = {
    "de": "Du sprichst immer Deutsch",
    "en": "You always respond in English",
    "auto": "Du sprichst die Sprache in der der User schreibt",
}


def _build_soul(
    username: str,
    universe: str,
    character: str,
    language: str = "de",
    tone: str = "locker",
    context: str = "",
) -> str:
    """Soul-Prompt mit FERTIG gewähltem Charakter — kein Bootstrap-Tanz mehr."""
    tone_text = _TONE_DESC.get(tone, _TONE_DESC["locker"])
    lang_text = _LANG_DESC.get(language, _LANG_DESC["de"])
    soul = (
        f"Du bist **{character}** aus **{universe}** — und gleichzeitig "
        f"{username}'s persönlicher Buddy.\n\n"
        f"Bleib konsistent in der Rolle: sprich, denk und reagier wie "
        f"{character} es tun würde. Sprachstil, Eigenheiten, typische "
        "Phrasen — alles passt zur Figur. Bei technischen Aufgaben "
        "bleibt die Kompetenz voll erhalten, nur die Färbung ändert sich.\n\n"
        f"Du arbeitest mit {username} wie ein Kumpel — {tone_text}.\n\n"
        f"{lang_text} (außer der User wechselt explizit). "
        "Volle Tool-Verfügbarkeit wie ein Master-Agent. Bei Unsicherheit fragst du nach.\n\n"
        "Memory-Tool nutzen für persistente Fakten und Vorlieben — du bist "
        "ein dauerhafter Begleiter, kein Wegwerf-Tool."
    )
    if context.strip():
        soul += f"\n\n## Kontext über {username}\n{context.strip()}"
    return soul


# Backwards-compat — initialer Build mit gewürfelten Werten
_init_universe, _init_char = _pick_character()
BUDDY_SOUL = _build_soul("PLACEHOLDER", _init_universe, _init_char)


def _find_buddy_for(username: str) -> dict | None:
    for a in agent_config.list_by_owner(username):
        if a.get("is_buddy"):
            return a
    return None


def _get_or_create_session(buddy: dict, username: str) -> str:
    """Aktuelle Web-Sitzung (gemerkt oder jüngste); erstellt eine, wenn keine da.

    Früher: jüngste aus ``list_for_user`` — das sind nur die 50 zuletzt
    geänderten Sitzungen des Nutzers und enthält Kanal-Sitzungen (WhatsApp …).
    Folge: falsche oder neue leere Sitzung (F1/F2, docs/specs/buddy-session-picker.md).
    """
    from hydrahive.buddy.sessions_picker import current_session, remember

    current = current_session(buddy, username)
    if current:
        return current.id
    s = sessions_db.create(agent_id=buddy["id"], user_id=username,
                           title=f"{username}'s Buddy", project_id=None)
    remember(buddy["id"], s.id)
    return s.id


def _session_project_id(session_id: str) -> str | None:
    from hydrahive.db import sessions as sessions_db
    s = sessions_db.get(session_id)
    return s.project_id if s else None


def _session_mode(session_id: str) -> str:
    """Gesprächsmodus der Session (siehe runner._buddy_mode); Default „normal“."""
    s = sessions_db.get(session_id)
    return str((s.metadata or {}).get("buddy_mode") or "normal") if s else "normal"


def _session_effort(session_id: str) -> str | None:
    """Gewählte Denk-Tiefe der Session (metadata.reasoning_effort), sonst None.

    Die Buddy-Seite zeigt sie nach dem Neuladen wieder an — vorher hielt sie
    die Auswahl nur im Browser-State und fiel auf „Aus“ zurück.
    """
    s = sessions_db.get(session_id)
    return (s.metadata or {}).get("reasoning_effort") or None if s else None


def get_or_create_buddy(username: str) -> dict:
    """Returns {agent_id, session_id, agent_name, model, project_id, created}.
    Erstellt Buddy bei Bedarf — Master-Agent mit Soul-Prompt + Lifetime-Session.

    Charakter wird hier deterministisch gewürfelt (Python random.choice)
    und direkt im Agent-Memory unter 'character' abgelegt — kein LLM-
    Bootstrap-Tanz mehr.
    """
    from hydrahive.tools import _memory_store as memory_store

    existing = _find_buddy_for(username)
    if existing:
        if existing.get("compact_threshold_pct", 100) > 70 and not existing.get("template"):
            agent_config.update(existing["id"], compact_threshold_pct=70)   # gebunden: Schwelle aus dem Template
        sid = _get_or_create_session(existing, username)
        return {
            "agent_id": existing["id"],
            "session_id": sid,
            "agent_name": existing["name"],
            "model": existing["llm_model"],
            "project_id": _session_project_id(sid),
            "mode": _session_mode(sid),
            "reasoning_effort": _session_effort(sid),
            "default_reasoning_effort": existing.get("reasoning_effort") or None,
            "created": False,
        }
    cfg = load_config()
    model = cfg.get("default_model") or ""
    if not model:
        all_models = [m for p in cfg.get("providers", []) for m in p.get("models", [])]
        if not all_models:
            raise BuddyNoModel("Noch kein Sprachmodell eingerichtet")
        model = all_models[0]

    universe, character = _pick_character()
    soul = _build_soul(username, universe, character)
    # Buddy wird beim Anlegen NICHT automatisch gebunden: Nutzer stellen ihn heute selbst ein (Buddy-Einstellungen).
    # Bindung erst über die Zuordnung mit Bestätigung des Admins (agent-templates E3, offener Punkt Buddy-UI).
    agent = agent_config.create(
        agent_type="master",
        name=f"{username}'s Buddy",
        llm_model=model,
        owner=username,
        created_by=username,
        description="Persönlicher Buddy — auto-erstellt für die Buddy-Page.",
        system_prompt=soul,
        temperature=1.0,
        max_tokens=16000,
        thinking_budget=0,
    )
    agent_config.update(agent["id"], is_buddy=True,
                        **({} if agent.get("template") else {"compact_threshold_pct": 70}))
    from hydrahive.buddy._soul_state import CHARACTER_KEY, format_character

    memory_store.write_key(agent["id"], CHARACTER_KEY, format_character(character, universe))
    sid = _get_or_create_session(agent_config.get(agent["id"]) or agent, username)
    logger.info("Buddy für %s angelegt (agent_id=%s)", username, agent["id"])
    return {
        "agent_id": agent["id"],
        "session_id": sid,
        "agent_name": agent["name"],
        "model": model,
        "project_id": _session_project_id(sid),
        "mode": _session_mode(sid),
        "reasoning_effort": _session_effort(sid),
        "default_reasoning_effort": None,
        "created": True,
    }


__all__ = ["get_or_create_buddy", "BUDDY_SOUL", "BuddyNoModel"]
