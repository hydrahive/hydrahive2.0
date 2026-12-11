"""Admin-Freigabe für privilegierte Container (Till 11.12.2026, Variante C; ziele/testbetrieb-projektagenten.md E1).

Privilegiert = root im Container ist root auf dem Server. Ohne Freigabe dürfen Projekt-Agenten nicht hinein; ein
HydraHive-Admin kann es je Container erlauben. Die Freigabe fällt bei jeder Änderung der Zuweisung weg. Host-Geräte und
raw.* bleiben immer gesperrt, auch mit Freigabe.
"""
from __future__ import annotations

import pytest

from hydrahive.containers import db as containers_db
from hydrahive.tools import _container_safety as cs
from hydrahive.tools import _shell_guard as g


@pytest.fixture
def project(client, admin_headers):
    r = client.post("/api/projects", headers=admin_headers,
                    json={"name": "Freigabe", "llm_model": "test/model", "members": []})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    r = client.post(f"/api/projects/{pid}/members/testuser", headers=admin_headers, json={"role": "admin"})
    assert r.status_code == 200, r.text
    yield pid
    client.delete(f"/api/projects/{pid}", headers=admin_headers)


@pytest.fixture
def ct(project, monkeypatch):
    c = containers_db.create("admin", "hh-priv-ct", "debian/12")
    containers_db.set_project(c.container_id, project)
    monkeypatch.setattr(g, "agent_type", lambda _aid: "project")
    monkeypatch.delenv("HH_PROTECTED_CONTAINERS", raising=False)
    yield c
    containers_db.delete(c.container_id)


def _state(monkeypatch, result):
    grund = {None: "", cs.PRIVILEGED: "Container ist privilegiert", cs.UNSAFE: "Gerät g vom Typ gpu"}[result]
    monkeypatch.setattr(cs, "explain", lambda _name: (result, grund))
    monkeypatch.setattr(cs, "check", lambda _name: result)
    monkeypatch.setattr(cs, "is_unsafe", lambda _name: result is not None)


EXEC = "incus exec hh-priv-ct -- apt-get install -y php"


def test_privilegiert_ohne_freigabe_gesperrt(project, ct, monkeypatch):
    _state(monkeypatch, cs.PRIVILEGED)
    assert g.check_text(EXEC, project) is not None


def test_privilegiert_mit_freigabe_erlaubt_und_bei_neuer_zuweisung_weg(project, ct, monkeypatch):
    _state(monkeypatch, cs.PRIVILEGED)
    containers_db.set_agent_privileged_ok(ct.container_id, True)
    assert g.check_text(EXEC, project) is None
    assert g.check_text("incus file push x hh-priv-ct/srv/", project) is None
    containers_db.set_project(ct.container_id, None)
    containers_db.set_project(ct.container_id, project)
    assert containers_db.get(ct.container_id).agent_privileged_ok is False
    assert g.check_text(EXEC, project) is not None


def test_freigabe_gilt_auch_bei_host_geraeten_ohne_gilt_sperre(project, ct, monkeypatch):
    """Admin-Freigabe ist die bewusste Entscheidung (VPS 11.12.: luckydevs-dev war gesperrt ohne Freigabe-Knopf)."""
    _state(monkeypatch, cs.UNSAFE)
    assert g.check_text(EXEC, project) is not None
    containers_db.set_agent_privileged_ok(ct.container_id, True)
    assert g.check_text(EXEC, project) is None


def test_admin_zuweisung_gibt_unsicheres_nicht_automatisch_frei(client, project, admin_headers, monkeypatch):
    """Review #905 N1: Server-Gerät/raw.* nur per ausdrücklichem Klick mit sichtbarem Grund."""
    _state(monkeypatch, cs.UNSAFE)
    c = containers_db.create("admin", "hh-unsafe-zu", "debian/12")
    try:
        r = client.post(f"/api/projects/{project}/servers/assign", headers=admin_headers,
                        json={"kind": "container", "id": c.container_id})
        assert r.status_code == 200, r.text
        assert containers_db.get(c.container_id).agent_privileged_ok is False
    finally:
        containers_db.delete(c.container_id)


def test_umbenennen_setzt_freigabe_zurueck(project, ct):
    """Review #905 N3: Agenten finden Container über den Namen – Umbenennen darf die Freigabe nicht mitnehmen."""
    containers_db.set_agent_privileged_ok(ct.container_id, True)
    containers_db.update_container_config(ct.container_id, name="hh-neuer-name")
    assert containers_db.get(ct.container_id).agent_privileged_ok is False


def test_admin_weist_zu_dann_automatisch_frei_sonst_nicht(client, project, admin_headers, auth_headers, monkeypatch):
    _state(monkeypatch, cs.PRIVILEGED)
    monkeypatch.setattr(g, "agent_type", lambda _aid: "project")
    a = containers_db.create("admin", "hh-admin-zu", "debian/12")
    u = containers_db.create("testuser", "hh-user-zu", "debian/12")
    try:
        for cid, headers in ((a.container_id, admin_headers), (u.container_id, auth_headers)):
            r = client.post(f"/api/projects/{project}/servers/assign", headers=headers, json={"kind": "container", "id": cid})
            assert r.status_code == 200, r.text
        assert containers_db.get(a.container_id).agent_privileged_ok is True
        assert containers_db.get(u.container_id).agent_privileged_ok is False
    finally:
        containers_db.delete(a.container_id)
        containers_db.delete(u.container_id)


def test_migration_073_gibt_bestand_frei():
    from pathlib import Path
    sql = (Path(__file__).resolve().parents[1] / "src/hydrahive/db/migrations/073_container_agent_bestand.sql").read_text()
    assert "UPDATE containers SET agent_privileged_ok = 1 WHERE project_id IS NOT NULL" in sql


def test_route_nur_fuer_admins(client, project, ct, admin_headers, auth_headers, monkeypatch):
    _state(monkeypatch, cs.PRIVILEGED)
    url = f"/api/projects/{project}/servers/container/{ct.container_id}/agent-privileged"
    assert client.put(url, headers=auth_headers, json={"allowed": True}).status_code == 403     # Projekt-Admin reicht nicht
    assert containers_db.get(ct.container_id).agent_privileged_ok is False
    r = client.put(url, headers=admin_headers, json={"allowed": True})
    assert r.status_code == 200 and r.json()["agent_privileged_ok"] is True
    servers = client.get(f"/api/projects/{project}/servers", headers=admin_headers).json()
    row = next(s for s in servers if s["id"] == ct.container_id)
    assert row["agent_privileged_ok"] is True and row["agent_safety"] == "privileged"
    assert client.put(url, headers=admin_headers, json={"allowed": False}).json()["agent_privileged_ok"] is False


def test_route_fremder_container_404(client, project, admin_headers):
    other = containers_db.create("admin", "hh-fremd-ct", "debian/12")
    try:
        r = client.put(f"/api/projects/{project}/servers/container/{other.container_id}/agent-privileged",
                       headers=admin_headers, json={"allowed": True})
        assert r.status_code == 404
        assert containers_db.get(other.container_id).agent_privileged_ok is False
    finally:
        containers_db.delete(other.container_id)


def test_projekt_rechte_nennt_grund_und_weg(project, ct, monkeypatch):
    from hydrahive.tools import projekt_rechte
    _state(monkeypatch, cs.PRIVILEGED)
    rows = projekt_rechte._containers_for(project)
    row = next(r for r in rows if r["name"] == "hh-priv-ct")
    assert row["erlaubte_aktionen"] == [] and "privilegiert" in row["grund"] and "Für Agenten freigeben" in row["grund"]
    containers_db.set_agent_privileged_ok(ct.container_id, True)
    row = next(r for r in projekt_rechte._containers_for(project) if r["name"] == "hh-priv-ct")
    assert "exec (inkl. Installieren)" in row["erlaubte_aktionen"] and "privilegiert" in row["hinweis"]
