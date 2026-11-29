"""Review Welle 3, R2: ``GET /api/auth/me`` bleibt – Aufrufer ist die VR-Brille (hydrahive2-modules/vr).

Die Brille bekommt beim Pairing einen API-Key und prüft ihn über diese Route (vr/tests/test_pairing.py). Diese Tests
halten den Vertrag im Kern fest: 200 mit gültigem Token bzw. API-Key, 401 ohne oder mit ungültigem Token.
"""
from __future__ import annotations

import inspect

ME = "/api/auth/me"


def test_me_mit_gueltigem_token_200(client, auth_headers):
    r = client.get(ME, headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == {"username": "testuser", "role": "user"}


def test_me_admin_token_liefert_rolle(client, admin_headers):
    r = client.get(ME, headers=admin_headers)
    assert r.status_code == 200
    assert r.json() == {"username": "admin", "role": "admin"}


def test_me_ohne_token_401(client):
    assert client.get(ME).status_code == 401


def test_me_mit_kaputtem_token_401(client):
    assert client.get(ME, headers={"Authorization": "Bearer kein.gueltiges.token"}).status_code == 401
    assert client.get(ME, headers={"Authorization": "Bearer hhk_gibtsnicht"}).status_code == 401


def test_me_mit_api_key_wie_die_vr_brille(client, auth_headers):
    """Der Weg der Brille: API-Key statt Login-Token. Nach dem Löschen des Keys ist er tot (401)."""
    created = client.post("/api/auth/apikeys", json={"name": "vr-test"}, headers=auth_headers)
    assert created.status_code == 201
    key = created.json()["key"]
    vr = {"Authorization": f"Bearer {key}"}
    r = client.get(ME, headers=vr)
    assert r.status_code == 200 and r.json()["username"] == "testuser"

    keys = client.get("/api/auth/apikeys?mine=true", headers=auth_headers).json()
    key_id = next(k["id"] for k in keys if k["name"] == "vr-test")
    assert client.delete(f"/api/auth/apikeys/{key_id}", headers=auth_headers).status_code == 204
    assert client.get(ME, headers=vr).status_code == 401


def test_me_traegt_den_nicht_entfernen_hinweis():
    from hydrahive.api.routes import auth
    doc = inspect.getdoc(auth.me) or ""
    assert "Aufrufer: VR-Brille (hydrahive2-modules/vr), nicht entfernen" in doc
