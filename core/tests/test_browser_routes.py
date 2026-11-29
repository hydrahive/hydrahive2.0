"""Browser-Erweiterung E1, Aufgabe 3: Routen unter /api/browser (Koppeln, Liste, Entfernen, Status)."""
from __future__ import annotations

import uuid

import pytest

from hydrahive.api.middleware import inbound_ratelimit, users
from hydrahive.browser import keys, pairing
from hydrahive.db.connection import db
from tests._own_rows import only_own_rows

BASE = "/api/browser"


@pytest.fixture(autouse=True)
def _frei(client):
    """Eigene Zeilen aufräumen, Rate-Limit je Test zurücksetzen (sonst falsche 429)."""
    inbound_ratelimit.reset()
    with only_own_rows("browser_keys", "browser_pairing_codes"):
        yield
    inbound_ratelimit.reset()


def _uid(username: str) -> str:
    return users.get_by_username(username)["user_id"]


def _pair(client, code: str, device: str = "Chrome auf Linux"):
    return client.post(f"{BASE}/pair", json={"code": code, "device_name": device})


def _code(client, headers, **body) -> str:
    r = client.post(f"{BASE}/pairing-codes", headers=headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()["code"]


def _gekoppelt(client, headers, device="Chrome auf Linux") -> dict:
    r = _pair(client, _code(client, headers), device)
    assert r.status_code == 200, r.text
    return r.json()


def _hhb(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


def _api_key_headers(username: str = "testuser", role: str = "user") -> dict:
    from hydrahive.api.middleware import api_keys
    return {"Authorization": f"Bearer {api_keys.create('browser-test', username, role, _uid(username))}"}


def test_pairing_ablauf_ende_zu_ende(client, auth_headers):
    created = client.post(f"{BASE}/pairing-codes", headers=auth_headers, json={})
    assert created.status_code == 201
    body = created.json()
    assert set(body) == {"code", "expires_at"} and len(body["code"]) >= 32
    paired = _pair(client, body["code"], "Mein Chrome")
    assert paired.status_code == 200
    data = paired.json()
    assert set(data) == {"key", "key_id", "username"} and data["username"] == "testuser"
    assert data["key"].startswith("hhb_") and data["key_id"] == data["key"][4:20]
    assert paired.headers.get("cache-control") == "no-store"
    status = client.get(f"{BASE}/status", headers=_hhb(data["key"]))
    assert status.status_code == 200
    s = status.json()
    assert set(s) == {"ok", "username", "device_name", "version", "commit"}
    assert s["ok"] is True and s["username"] == "testuser" and s["device_name"] == "Mein Chrome" and s["version"]
    health = client.get("/api/health").json()
    assert (s["version"], s["commit"]) == (health["version"], health["commit"])


def test_code_nur_einmal_ueber_die_route(client, auth_headers):
    code = _code(client, auth_headers)
    assert _pair(client, code).status_code == 200
    again = _pair(client, code)
    assert again.status_code == 401 and again.json()["detail"]["code"] == "pairing_code_invalid"


def test_code_mit_leerzeichen_und_zeilenumbruch(client, auth_headers):
    code = _code(client, auth_headers)
    assert _pair(client, f"  {code}\n").status_code == 200


def test_ttl_im_body_grenzen(client, auth_headers):
    assert client.post(f"{BASE}/pairing-codes", headers=auth_headers, json={"ttl_seconds": 30}).status_code == 201
    assert client.post(f"{BASE}/pairing-codes", headers=auth_headers, json={"ttl_seconds": 3600}).status_code == 201
    for bad in (29, 3601, 0, -1):
        assert client.post(f"{BASE}/pairing-codes", headers=auth_headers, json={"ttl_seconds": bad}).status_code == 422
    assert client.post(f"{BASE}/pairing-codes", headers=auth_headers).status_code == 201       # ganz ohne Body


def test_pair_falscher_code_401_gleiche_antwort(client, auth_headers):
    verbraucht = _code(client, auth_headers)
    assert _pair(client, verbraucht).status_code == 200
    abgelaufen = _code(client, auth_headers, ttl_seconds=30)
    with db() as conn:
        conn.execute("UPDATE browser_pairing_codes SET expires_at = '2000-01-01T00:00:00Z' WHERE code_hmac = ?",
                     (pairing.code_digest(abgelaufen),))
    antworten = [_pair(client, c) for c in (verbraucht, abgelaufen, "x" * 43, "kurz", "ä" * 40, "A" * 200)]
    assert {r.status_code for r in antworten} == {401}
    assert {r.text for r in antworten} == {antworten[0].text}                  # byte-gleiche Antwort
    assert antworten[0].json() == {"detail": {"code": "pairing_code_invalid"}}


def test_pair_ungueltiger_geraetename_gleicher_fehler_und_code_bleibt_gueltig(client, auth_headers):
    code = _code(client, auth_headers)
    falsch = _pair(client, "x" * 43)
    for name in ("", "   ", "x" * 65, "a\x00b"):
        r = _pair(client, code, name)
        assert r.status_code == 401 and r.text == falsch.text, (name, r.status_code, r.text)   # nicht von „Code falsch“ zu unterscheiden
    assert _pair(client, code).status_code == 200                              # Name fehlerhaft → Code nicht verbraucht


def test_pair_ohne_login_und_mit_beliebigem_header_funktioniert_nur_mit_code(client, auth_headers):
    code = _code(client, auth_headers)
    r = client.post(f"{BASE}/pair", json={"code": code, "device_name": "A"}, headers={"Authorization": "Bearer unsinn"})
    assert r.status_code == 200                                                # offene Route: Header ist egal, der Code zählt
    assert client.post(f"{BASE}/pair", json={"device_name": "A"}).status_code == 422
    assert client.post(f"{BASE}/pair", json={"code": code, "device_name": "A", "extra": 1}).status_code == 422


def test_pair_ratelimit_429(client):
    for _ in range(10):
        assert _pair(client, "x" * 43).status_code == 401
    r = _pair(client, "x" * 43)
    assert r.status_code == 429 and r.json()["detail"]["code"] == "too_many_pairing_attempts"


def test_pair_ratelimit_gegenprobe_ohne_limit_bleibt_401(client, monkeypatch):
    from hydrahive.api.routes import browser as browser_routes
    monkeypatch.setattr(browser_routes, "check_rate", lambda *a, **k: (True, 0))
    assert [_pair(client, "x" * 43).status_code for _ in range(12)] == [401] * 12


def test_pair_ratelimit_je_ip_nicht_global(client):
    for _ in range(10):
        _pair(client, "x" * 43)
    assert _pair(client, "x" * 43).status_code == 429
    inbound_ratelimit.reset()
    assert _pair(client, "x" * 43).status_code == 401


def test_widerruf_dann_status_401(client, auth_headers):
    """B3: gekoppelten Browser sehen und widerrufen; danach 401 mit dem alten Schlüssel."""
    paired = _gekoppelt(client, auth_headers)
    assert client.get(f"{BASE}/status", headers=_hhb(paired["key"])).status_code == 200
    listed = client.get(f"{BASE}/keys", headers=auth_headers).json()
    assert [k["key_id"] for k in listed] == [paired["key_id"]]
    gone = client.delete(f"{BASE}/keys/{paired['key_id']}", headers=auth_headers)
    assert gone.status_code == 204 and gone.content == b""
    r = client.get(f"{BASE}/status", headers=_hhb(paired["key"]))
    assert r.status_code == 401 and r.json()["detail"]["code"] == "invalid_token"
    assert client.get(f"{BASE}/keys", headers=auth_headers).json() == []


def test_widerruf_gegenprobe_ohne_widerruf_bleibt_status_200(client, auth_headers):
    paired = _gekoppelt(client, auth_headers)
    assert client.get(f"{BASE}/status", headers=_hhb(paired["key"])).status_code == 200
    assert client.get(f"{BASE}/status", headers=_hhb(paired["key"])).status_code == 200      # ohne DELETE weiter gültig


def test_widerruf_fremder_key_404(client, auth_headers, admin_headers):
    fremd = _gekoppelt(client, admin_headers, "Admin-Chrome")
    r = client.delete(f"{BASE}/keys/{fremd['key_id']}", headers=auth_headers)
    assert r.status_code == 404 and r.json()["detail"]["code"] == "browser_key_not_found"
    assert client.get(f"{BASE}/status", headers=_hhb(fremd["key"])).status_code == 200      # bleibt gültig
    assert client.delete(f"{BASE}/keys/{'0' * 16}", headers=auth_headers).status_code == 404
    assert client.delete(f"{BASE}/keys/nicht-hex", headers=auth_headers).status_code == 404
    assert client.delete(f"{BASE}/keys/{fremd['key_id']}", headers=admin_headers).status_code == 204


def test_widerruf_gegenprobe_ohne_besitzerpruefung_waere_fremder_key_weg(client, auth_headers, admin_headers, monkeypatch):
    fremd = _gekoppelt(client, admin_headers, "Admin-Chrome")
    real = keys.revoke_key
    monkeypatch.setattr(keys, "revoke_key", lambda *, user_id, key_id: real(user_id=users.get_by_username("admin")["user_id"], key_id=key_id))
    assert client.delete(f"{BASE}/keys/{fremd['key_id']}", headers=auth_headers).status_code == 204
    monkeypatch.undo()
    assert client.get(f"{BASE}/status", headers=_hhb(fremd["key"])).status_code == 401      # so sähe der Fehler aus


def test_code_erzeugen_nicht_mit_api_key_und_nicht_mit_hhb(client, auth_headers):
    paired = _gekoppelt(client, auth_headers)
    api = client.post(f"{BASE}/pairing-codes", headers=_api_key_headers(), json={})
    assert api.status_code == 403 and api.json()["detail"]["code"] == "session_required"
    hhb = client.post(f"{BASE}/pairing-codes", headers=_hhb(paired["key"]), json={})
    assert hhb.status_code == 401 and hhb.json()["detail"]["code"] == "invalid_token"
    assert client.post(f"{BASE}/pairing-codes", json={}).status_code == 401


def test_schluessel_verwaltung_nicht_mit_api_key_und_nicht_mit_hhb(client, auth_headers):
    paired = _gekoppelt(client, auth_headers)
    for headers, want in ((_api_key_headers(), 403), (_hhb(paired["key"]), 401), ({}, 401)):
        assert client.get(f"{BASE}/keys", headers=headers).status_code == want
        assert client.delete(f"{BASE}/keys/{paired['key_id']}", headers=headers).status_code == want
    assert client.get(f"{BASE}/status", headers=_hhb(paired["key"])).status_code == 200      # nichts davon hat ihn berührt


def test_liste_zeigt_nur_eigene_ohne_digest(client, auth_headers, admin_headers):
    mein = _gekoppelt(client, auth_headers, "Mein Chrome")
    _gekoppelt(client, admin_headers, "Admin-Chrome")
    r = client.get(f"{BASE}/keys", headers=auth_headers)
    assert r.status_code == 200
    rows = r.json()
    assert [k["key_id"] for k in rows] == [mein["key_id"]]
    assert set(rows[0]) == {"key_id", "device_name", "created_at", "last_seen_at"} and rows[0]["device_name"] == "Mein Chrome"
    assert mein["key"] not in r.text and "hmac" not in r.text and "Admin-Chrome" not in r.text
    admin_rows = client.get(f"{BASE}/keys", headers=admin_headers).json()
    assert [k["device_name"] for k in admin_rows] == ["Admin-Chrome"]                        # auch Admins sehen nur ihre


def test_status_mit_jwt_401(client, auth_headers, admin_headers):
    """Nur ein hhb_-Schlüssel gilt am Status: Login-Token, API-Key, kein Header, kaputter Schlüssel → 401."""
    paired = _gekoppelt(client, auth_headers)
    for headers in (auth_headers, admin_headers, _api_key_headers(), {}, _hhb("hhb_kaputt"), _hhb(paired["key"][:-1] + "x")):
        r = client.get(f"{BASE}/status", headers=headers)
        assert r.status_code == 401 and r.json()["detail"]["code"] == "invalid_token", headers
    assert client.get(f"{BASE}/status", headers=_hhb(paired["key"])).status_code == 200


def test_status_nach_loeschen_des_nutzers_401(client):
    name = f"bk-{uuid.uuid4().hex[:8]}"
    uid = users.create(name, "pw-123456", "user")
    try:
        key = keys.issue_key(user_id=uid, device_name="Chrome").key
        assert client.get(f"{BASE}/status", headers=_hhb(key)).status_code == 200
        users.delete(name)
        assert client.get(f"{BASE}/status", headers=_hhb(key)).status_code == 401
    finally:
        users.delete(name)


def test_hhb_oeffnet_keine_andere_route(client, auth_headers):
    """Der Schlüssel aus /pair ist ein Browser-Schlüssel: Admin- und Tresor-Routen bleiben zu (B2)."""
    paired = _gekoppelt(client, auth_headers)
    for path in ("/api/users", "/api/credentials", "/api/auth/me", "/api/agents", f"{BASE}/keys"):
        assert client.get(path, headers=_hhb(paired["key"])).status_code == 401, path


def test_nur_ein_weg_zum_status_mit_require_browser_key(client):
    from hydrahive.api import main
    from tests.test_browser_keys import BROWSER_KEY_ROUTES, _routes_with_browser_key
    assert BROWSER_KEY_ROUTES == {("GET", "/api/browser/status")}
    assert _routes_with_browser_key(main.app) == BROWSER_KEY_ROUTES
