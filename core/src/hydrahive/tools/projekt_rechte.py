"""Lesendes Rechte-Werkzeug für Projekt-Agenten/Spezialisten (Etappe E1, T04).

Zeigt für den laufenden Agenten: dem Projekt zugewiesene incus-Container mit erlaubten Aktionen
(Allowlist aus `_incus_allow.py`/`_shell_guard.py` — EINE Quelle der Wahrheit, kein eigener Text),
den Ausführungsort des Projekts (`projects/execution.py`: host oder Container) sowie fehlende Rechte
mit Grund (kein Projekt-Kontext, kein Container zugewiesen, Container privilegiert/mit Host-Disk).

Kein Cache über den Aufruf hinaus: jeder Aufruf liest Container-DB und `incus config show` neu — ein
Rechteentzug (Zuweisung entfernt, Container nachträglich privilegiert) wirkt beim NÄCHSTEN Aufruf.
"""
from __future__ import annotations

from hydrahive.tools.base import Tool, ToolContext, ToolResult

_DESCRIPTION = (
    "Zeigt dir, was du JETZT darfst: dem Projekt zugewiesene Testcontainer mit den dort erlaubten Aktionen "
    "(exec/installieren, Dateien hoch-/runterladen, starten/stoppen/Status), den Ausführungsort des Projekts "
    "(Server oder Container) und – falls nichts erlaubt ist – warum nicht. Kein Cache: ruf es erneut auf, "
    "wenn sich an deinen Rechten etwas geändert haben könnte."
)

_SCHEMA = {"type": "object", "properties": {}, "required": []}

_CONTAINER_ACTIONS = ["exec (inkl. Installieren)", "file push", "file pull", "info", "start", "stop",
                      "restart", "config show"]


def _execution_info(project_id: str | None) -> dict:
    from hydrahive.projects import execution as proj_execution
    from hydrahive.projects._config_io import get as get_project
    project = get_project(project_id) if project_id else None
    try:
        eff = proj_execution.of(project)
    except proj_execution.ExecutionError as e:
        return {"mode": "unbekannt", "fehler": e.code}
    return dict(eff)


def _containers_for(project_id: str) -> list[dict]:
    from hydrahive.containers import db as containers_db
    from hydrahive.tools import _container_safety as cs
    from hydrahive.tools._container_assign import assigned
    out = []
    try:
        containers = containers_db.list_for_project(project_id)
    except Exception:
        return [{"fehler": "Container-Liste des Projekts konnte nicht gelesen werden"}]
    for c in containers:
        row: dict = {"name": c.name, "erlaubte_aktionen": []}
        if (c.node_id or "local") != "local":
            row["grund"] = "läuft auf einem anderen Knoten – incus auf diesem Server meint damit einen anderen Container"
        elif assigned(c.name, project_id, safe=True):          # dieselbe Prüfung wie die Shell-Sperre
            row["erlaubte_aktionen"] = list(_CONTAINER_ACTIONS)
            if c.agent_privileged_ok:
                row["hinweis"] = ("Container ist privilegiert und von einem Admin für Agenten freigegeben – root im "
                                  "Container ist root auf dem Server. Vorsichtig arbeiten.")
        elif not assigned(c.name, project_id):
            row["grund"] = "geschützter HydraHive-Container – für Agenten gesperrt"
        elif cs.check(c.name) == cs.PRIVILEGED:
            row["grund"] = ("Container ist privilegiert und (noch) nicht für Agenten freigegeben. Ein Admin kann ihn "
                            "im Projekt unter ‚Server‘ freigeben – oder einen unprivilegierten Container zuweisen. "
                            "Melde das als Blocker, statt einen anderen Weg zu suchen.")
        else:
            row["grund"] = ("Container reicht Server-Geräte durch (Host-Pfad, Socket, USB, GPU …) oder hat raw.*-"
                            "Einstellungen, oder die Prüfung ist fehlgeschlagen – für Agenten gesperrt. Melde das als "
                            "Blocker.")
        out.append(row)
    return out


async def _execute(args: dict, ctx: ToolContext) -> ToolResult:
    from hydrahive.tools import _incus_allow

    out: dict = {"ausfuehrungsort": _execution_info(ctx.project_id), "incus_regel": _incus_allow.RULE_TEXT}
    if not ctx.project_id:
        out["container"] = []
        out["hinweis"] = "Kein Projekt-Kontext in diesem Lauf – deshalb keine incus-Rechte (fail-closed)."
        return ToolResult.ok(out)

    containers = _containers_for(ctx.project_id)
    out["container"] = containers
    if not any(c.get("erlaubte_aktionen") for c in containers):
        out["hinweis"] = ("Kein Container für dieses Projekt erlaubt – Grund steht je Container. Ist keiner "
                           "zugewiesen: ein Projekt-Admin weist im Projekt unter ‚Server‘ einen zu.")
    return ToolResult.ok(out)


TOOL = Tool(name="projekt_rechte", description=_DESCRIPTION, schema=_SCHEMA, execute=_execute, category="agents")
