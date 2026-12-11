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


def assigned(name: str, project_id: str | None, *, safe: bool = False) -> bool:
    """Dem Projekt zugewiesen (Incus-Instanzname = Container.name, containers/lifecycle.py), lokal,
    nicht geschützt. `safe=True`: zusätzlich live prüfen, dass der Container nicht privilegiert ist und
    kein Host-Disk-Gerät hat (_container_safety.is_unsafe) – nötig für exec/file/Lebenszyklus, nicht für
    reines Lesen (info/config show). Ohne Projekt, bei DB-Fehler oder kaputter Sicherheitsprüfung: nein
    (fail-closed)."""
    if not project_id or name in protected_containers() or name in _ALWAYS_PROTECTED:
        return False
    try:
        from hydrahive.containers import db as containers_db
        ok = any(c.name == name and (c.node_id or "local") == "local"
                 for c in containers_db.list_for_project(project_id))
    except Exception:
        return False
    if not ok or not safe:
        return ok
    try:
        from hydrahive.tools._container_safety import is_unsafe
        return not is_unsafe(name)
    except Exception:
        return False
