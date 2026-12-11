"""E1/T04: lesendes Rechte-Werkzeug `projekt_rechte`.

Zeigt zugewiesene Container + erlaubte Aktionen + Ausführungsort + fehlende Rechte mit Grund. Kein
Cache über den Aufruf hinaus: Rechteentzug (Zuweisung weg, Container nachträglich unsicher) muss beim
NÄCHSTEN Aufruf sichtbar sein — hier per zwei Aufrufen in derselben Test-Funktion simuliert (echter
Agentenlauf/Chat ist nur per Live-Probe zu belegen, siehe Bericht).
"""
from __future__ import annotations

import asyncio

import pytest

from hydrahive.containers import db as containers_db
from hydrahive.containers.models import Container
from hydrahive.tools import _container_safety, projekt_rechte
from hydrahive.tools.base import ToolContext

PID = "proj-1"


def _ct(name: str, node: str = "local") -> Container:
    return Container(container_id=f"id-{name}", owner="till", name=name, image="debian/12", network_mode="nat",
                     desired_state="running", actual_state="running", created_at="", updated_at="", project_id=PID,
                     node_id=node)


def _ctx(tmp_path, project_id=PID) -> ToolContext:
    return ToolContext(session_id="s", agent_id="a1", user_id="till", workspace=tmp_path, project_id=project_id)


def test_zeigt_zugewiesenen_container_mit_erlaubten_aktionen(monkeypatch, tmp_path):
    monkeypatch.setattr(containers_db, "list_for_project", lambda pid: [_ct("hh-test")])
    monkeypatch.setattr(_container_safety, "is_unsafe", lambda name: False)
    res = asyncio.run(projekt_rechte._execute({}, _ctx(tmp_path)))
    assert res.success
    [entry] = res.output["container"]
    assert entry["name"] == "hh-test"
    assert "exec (inkl. Installieren)" in entry["erlaubte_aktionen"]
    assert "file push" in entry["erlaubte_aktionen"] and "start" in entry["erlaubte_aktionen"]


@pytest.mark.parametrize("befund, wort", [(_container_safety.PRIVILEGED, "privilegiert"),
                                           (_container_safety.UNSAFE, "gpu")])
def test_unsicherer_container_ohne_erlaubte_aktionen_mit_grund(monkeypatch, tmp_path, befund, wort):
    monkeypatch.setattr(containers_db, "list_for_project", lambda pid: [_ct("hh-priv")])
    monkeypatch.setattr(_container_safety, "is_unsafe", lambda name: True)
    monkeypatch.setattr(_container_safety, "check", lambda name: befund)
    monkeypatch.setattr(_container_safety, "explain",
                        lambda name: (befund, "Container ist privilegiert" if befund == _container_safety.PRIVILEGED
                                      else "Gerät g vom Typ gpu reicht Server-Hardware durch"))
    res = asyncio.run(projekt_rechte._execute({}, _ctx(tmp_path)))
    [entry] = res.output["container"]
    assert entry["erlaubte_aktionen"] == []
    assert wort in entry["grund"] and "Blocker" in entry["grund"]
    assert "hinweis" in res.output


def test_ohne_projekt_kontext_keine_container_mit_grund(tmp_path):
    res = asyncio.run(projekt_rechte._execute({}, _ctx(tmp_path, project_id=None)))
    assert res.success
    assert res.output["container"] == []
    assert "Kein Projekt-Kontext" in res.output["hinweis"]


def test_ausfuehrungsort_host_ohne_projekt_eintrag(monkeypatch, tmp_path):
    from hydrahive.projects import _config_io
    monkeypatch.setattr(_config_io, "get", lambda pid: {"id": pid, "name": "x"})
    monkeypatch.setattr(containers_db, "list_for_project", lambda pid: [])
    res = asyncio.run(projekt_rechte._execute({}, _ctx(tmp_path)))
    assert res.output["ausfuehrungsort"]["mode"] == "host"


def test_rechteentzug_wirkt_beim_naechsten_aufruf_ohne_cache(monkeypatch, tmp_path):
    """Kein Cache über den Aufruf hinaus (E1-Vorgabe): erster Aufruf sieht den Container, nach Entzug
    der Zuweisung sieht der ZWEITE Aufruf ihn nicht mehr – ohne Neustart oder Reset irgendeines Caches."""
    assigned = {"val": [_ct("hh-test")]}
    monkeypatch.setattr(containers_db, "list_for_project", lambda pid: assigned["val"])
    monkeypatch.setattr(_container_safety, "is_unsafe", lambda name: False)
    ctx = _ctx(tmp_path)

    res1 = asyncio.run(projekt_rechte._execute({}, ctx))
    assert len(res1.output["container"]) == 1 and res1.output["container"][0]["erlaubte_aktionen"]

    assigned["val"] = []   # Zuweisung entzogen (Oberfläche/Admin)
    res2 = asyncio.run(projekt_rechte._execute({}, ctx))
    assert res2.output["container"] == []
    assert "hinweis" in res2.output


def test_anderer_knoten_ohne_erlaubte_aktionen_mit_grund(monkeypatch, tmp_path):
    monkeypatch.setattr(containers_db, "list_for_project", lambda pid: [_ct("hh-fern", node="node-2")])
    res = asyncio.run(projekt_rechte._execute({}, _ctx(tmp_path)))
    [entry] = res.output["container"]
    assert entry["erlaubte_aktionen"] == [] and "Knoten" in entry["grund"]


def test_db_fehler_liefert_fehlereintrag_statt_absturz(monkeypatch, tmp_path):
    def boom(_pid):
        raise RuntimeError("db weg")
    monkeypatch.setattr(containers_db, "list_for_project", boom)
    res = asyncio.run(projekt_rechte._execute({}, _ctx(tmp_path)))
    assert res.success
    assert res.output["container"] and "fehler" in res.output["container"][0]


def test_tool_registriert_und_in_project_specialist_defaults():
    from hydrahive.agents._defaults import DEFAULT_TOOLS
    from hydrahive.tools import REGISTRY
    assert "projekt_rechte" in REGISTRY
    assert "projekt_rechte" in DEFAULT_TOOLS["project"]
    assert "projekt_rechte" in DEFAULT_TOOLS["specialist"]
