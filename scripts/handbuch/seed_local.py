#!/usr/bin/env python3
"""Handbuch-Beispieldaten, die keine Schreib-API haben – läuft AUF der Instanz (docs/specs/handbuch-screenshots.md §3.1).

Voraussetzung: seed.py ist gelaufen (Nutzer, Agenten, Projekte, leere Chat-Sessions existieren). Dieses Skript füllt dann
- Gedächtnis-Einträge  (tools/_memory_store),
- Chat-Verläufe mit vorgefertigten Antworten in die vorhandenen Sessions (db/messages) – ohne KI, ohne Kosten,
- Kristalle (tools/_crystallize_storage, agents/<id>/crystals.jsonl).
- Sitzungsliste der Agenten (tools/_sessions), damit der Reiter „Sessions“ die Gespräche zeigt.
Es benutzt ausschließlich die Speicher-Funktionen des Kerns: kein rohes SQL, kein Löschen, kein KI-Aufruf.

Aufruf vom Entwicklungsrechner, nach seed.py (Dateien nach /tmp, nicht ins Git-Checkout der Instanz):

    incus file push scripts/handbuch/seed_local.py scripts/handbuch/daten.json handbuch/tmp/handbuch-seed/
    incus exec handbuch -- sh -c 'chown -R hydrahive /tmp/handbuch-seed && cd /tmp && \\
        sudo -u hydrahive /opt/hydrahive2/.venv/bin/python /tmp/handbuch-seed/seed_local.py'

Es muss das Dienst-Konto sein (sonst gehören die neuen Dateien root). Wiederholbar: Vorhandenes wird erkannt und nicht
angefasst. Nachrichten haben feste IDs und Zeiten aus daten.json – nach `incus snapshot restore handbuch leer` und
erneutem Lauf entsteht derselbe Stand. Vorab werden ALLE Ziele aufgelöst; fehlt eines, wird nichts geschrieben.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATEN = HERE / "daten.json"
NAMESPACE = uuid.UUID("6f1c2f0e-4a7b-5c1e-9d3a-0a7e5b1d2c3f")   # fest: gleiche Nachrichten-IDs nach jedem Zurücksetzen
SCHRITT = timedelta(seconds=45)                                  # Abstand der Nachrichten im Chat


class SeedLocalError(Exception):
    """Ein Ziel fehlt (seed.py nicht gelaufen) oder das Skript läuft am falschen Ort."""


def message_id(owner: str, titel: str, n: int) -> str:
    """Feste ID der n-ten Nachricht eines Chats – gleich bei jedem Lauf und auf jeder Instanz."""
    return str(uuid.uuid5(NAMESPACE, f"{owner}|{titel}|{n}"))


def _zeit(start: str, n: int) -> str:
    return (datetime.fromisoformat(start) + n * SCHRITT).isoformat(timespec="milliseconds")


def _crystal_id(owner: str, titel: str) -> str:
    return "crys_seed_" + hashlib.sha1(f"{owner}|{titel}".encode()).hexdigest()[:12]


def _owner_uid(path: Path) -> int:
    return path.stat().st_uid


def _lookup(daten: dict) -> dict:
    """Agenten, Projekte und Sessions auflösen. Fehlt etwas: SeedLocalError, bevor irgendetwas geschrieben wird."""
    from hydrahive.agents import config as agent_config
    from hydrahive.db import sessions as sessions_db
    from hydrahive.projects import config as project_config

    fehlt: list[str] = []
    projects = {p["name"]: p["id"] for p in project_config.list_all()}
    agents: dict[tuple[str, str], str] = {}

    def agent(owner: str, name: str) -> str | None:
        key = (owner, name)
        if key not in agents:
            found = [a["id"] for a in agent_config.list_by_owner(owner) if a.get("name") == name]
            if found:
                agents[key] = found[0]
        if key not in agents:
            fehlt.append(f"Agent „{name}“ von {owner}")
        return agents.get(key)

    def project(name: str | None) -> str | None:
        if not name:
            return None
        if name not in projects:
            fehlt.append(f"Projekt „{name}“")
        return projects.get(name)

    sessions: dict[tuple[str, str], object] = {}

    def session(owner: str, agent_name: str, titel: str):
        key = (owner, titel)
        if key not in sessions:
            aid = agent(owner, agent_name)
            hit = [s for s in sessions_db.list_for_user(owner, limit=100000)
                   if s.agent_id == aid and s.title == titel] if aid else []
            if hit:
                sessions[key] = hit[0]
        if key not in sessions:
            fehlt.append(f"Chat-Session „{titel}“ von {owner}")
        return sessions.get(key)

    mem = [(g, agent(g["besitzer"], g["agent"]), project(g.get("projekt"))) for g in daten["gedaechtnis"]]
    chats = [(c, session(c["besitzer"], c["agent"], c["titel"])) for c in daten["chats"]]
    by_title = {(c["besitzer"], c["titel"]): c for c in daten["chats"]}
    kris = []
    for k in daten["kristalle"]:
        chat = by_title.get((k["besitzer"], k["chat"]))
        kris.append((k, chat, session(k["besitzer"], chat["agent"], k["chat"]) if chat else None))
        if chat is None:
            fehlt.append(f"Chat „{k['chat']}“ für Kristall (nicht in daten.json)")
    if fehlt:
        einzeln = "; ".join(dict.fromkeys(fehlt))
        raise SeedLocalError(f"Es fehlt: {einzeln}. Zuerst seed.py laufen lassen (legt Agenten, Projekte und Sessions "
                             "über die API an). Es wurde nichts geschrieben.")
    return {"mem": mem, "chats": chats, "kris": kris}


def run(daten: dict) -> dict:
    """Spielt Gedächtnis, Chat-Verläufe und Kristalle ein. → {"angelegt": [...], "vorhanden": [...]}."""
    from hydrahive.db import messages as messages_db
    from hydrahive.tools import _crystallize_storage, _memory_store, _sessions

    ziele = _lookup(daten)
    angelegt: list[str] = []
    vorhanden: list[str] = []

    for g, aid, pid in ziele["mem"]:
        label = f"Gedächtnis {g['key']} ({g['agent']})"
        alt = _memory_store.read_entry(aid, g["key"])
        if alt is not None and alt.get("content") == g["inhalt"] and alt.get("project") == pid:
            vorhanden.append(label)
            continue
        _memory_store.write_key(aid, g["key"], g["inhalt"], project=pid, check_contradictions=False)
        angelegt.append(label)

    for c, s in ziele["chats"]:
        label = f"Chat-Verlauf {c['titel']} ({c['besitzer']})"
        neu = False
        for n, m in enumerate(c["nachrichten"]):
            mid = message_id(c["besitzer"], c["titel"], n)
            if messages_db.get(mid) is not None:
                continue
            rolle = "user" if m["von"] == "nutzer" else "assistant"
            inhalt = m["text"] if rolle == "user" else [{"type": "text", "text": m["text"]}]
            messages_db.append(s.id, rolle, inhalt, message_id=mid, created_at=_zeit(c["start"], n),
                               metadata={"handbuch_seed": True})
            neu = True
        # Eintrag in der Sitzungsliste des Agenten (sonst legt ihn erst der Runner beim ersten echten Lauf an) –
        # ohne ihn bleibt der Reiter „Sessions“ auf der Seite Gedächtnis leer (Probelauf Screenshots 29.11.).
        if _sessions.session_get(s.agent_id, s.id) is None:
            erste = next((m["text"] for m in c["nachrichten"] if m["von"] == "nutzer"), None)
            _sessions.session_start(s.agent_id, s.id, project=s.project_id, first_prompt=erste)
            neu = True
        (angelegt if neu else vorhanden).append(label)

    for k, c, s in ziele["kris"]:
        label = f"Kristall {k['chat']} ({k['besitzer']})"
        if _crystallize_storage.get_crystal(s.agent_id, s.id) is not None:
            vorhanden.append(label)
            continue
        _crystallize_storage.save_crystal(s.agent_id, {
            "id": _crystal_id(k["besitzer"], k["chat"]),
            "session_id": s.id,
            "agent_id": s.agent_id,
            "project": s.project_id,
            "created_at": _zeit(c["start"], len(c["nachrichten"])),
            "narrative": k["narrative"],
            "key_outcomes": list(k["ergebnisse"]),
            "files_affected": [],
            "lessons": list(k["lehren"]),
            "source_observation_ids": [],
            "observation_count": 0,
        })
        angelegt.append(label)
    return {"angelegt": angelegt, "vorhanden": vorhanden}


def main(argv: list[str]) -> int:
    try:
        from hydrahive.settings import settings
        if os.geteuid() == 0 and _owner_uid(settings.data_dir) != 0:
            raise SeedLocalError("Läuft als root, die Daten gehören aber dem Dienst-Konto. Bitte als Dienst-Konto "
                                 "starten: sudo -u hydrahive /opt/hydrahive2/.venv/bin/python <dieses Skript>")
        out = run(json.loads(DATEN.read_text(encoding="utf-8")))
    except SeedLocalError as e:
        print(str(e), file=sys.stderr)
        return 2
    print(f"seed_local: {len(out['angelegt'])} angelegt, {len(out['vorhanden'])} schon vorhanden")
    for line in out["angelegt"]:
        print(f"  + {line}")
    for line in out["vorhanden"]:
        print(f"  = {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
