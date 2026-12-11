"""Ist ein incus-Container einem Projekt zugewiesen (und ggf. sicher genug)?

Eine Quelle der Wahrheit für `_shell_guard.py` (exec) und `_incus_allow.py` (die übrigen Allowlist-
Befehle) – beide rufen `assigned()` auf, damit „zugewiesen“ überall dasselbe bedeutet
(hydrahive2-modules/ziele/testbetrieb-projektagenten.md, E1).
"""
from __future__ import annotations

import re

from hydrahive.tools._container_exec import protected_containers

CT_NAME = re.compile(r"[a-zA-Z][a-zA-Z0-9-]{0,62}")   # = containers/models.NAME_RE

# HydraHive-eigene Container, die selbst bei Zuweisung nie als Ziel gelten (wie protected_containers,
# aber fest verdrahtet statt per ENV – flowki trägt Zugangsdaten, die nicht für jedes Projekt gelten).
_ALWAYS_PROTECTED = frozenset({"flowki"})


def _entry(name: str, project_id: str):
    from hydrahive.containers import db as containers_db
    return next((c for c in containers_db.list_for_project(project_id)
                 if c.name == name and (c.node_id or "local") == "local"), None)


def assigned(name: str, project_id: str | None, *, safe: bool = False) -> bool:
    """Dem Projekt zugewiesen (Incus-Instanzname = Container.name, containers/lifecycle.py), lokal, nicht geschützt.

    `safe=True` (exec/file/start/stop …): Container mit Admin-Freigabe (Container.agent_privileged_ok) gehen immer –
    die Freigabe ist die bewusste Entscheidung eines HydraHive-Admins; vor #903 zugewiesene Container haben sie
    automatisch (Migration 073, kein Rückschritt). Ohne Freigabe: nur wenn die Live-Prüfung (_container_safety) nichts
    findet. Ohne Projekt, bei DB-Fehler: nein (fail-closed)."""
    if not project_id or name in protected_containers() or name in _ALWAYS_PROTECTED:
        return False
    try:
        entry = _entry(name, project_id)
    except Exception:
        return False
    if entry is None:
        return False
    if not safe:
        return True
    try:
        from hydrahive.tools import _container_safety as cs
        return bool(entry.agent_privileged_ok) or not cs.is_unsafe(name)
    except Exception:
        return False
