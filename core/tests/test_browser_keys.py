"""Browser-Erweiterung E1, Aufgabe 2: Browser-Schlüssel hhb_ – eigener Typ, eigene Prüfung, an normalen Routen wertlos."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI

from hydrahive.api import auth_guard
from hydrahive.api.middleware import users
from hydrahive.api.middleware._resolve import resolve_credential
from hydrahive.browser import keys, pairing
from hydrahive.browser.auth import BROWSER_KEY_PREFIX, require_browser_key
from hydrahive.db.connection import db
from tests._own_rows import only_own_rows

# Feste Menge der Routen, die den Browser-Schlüssel annehmen dürfen (Plan Aufgabe 3; bis dahin eine Teilmenge).
BROWSER_KEY_ROUTES = {("GET", "/api/browser/status")}


@pytest.fixture
def rows(client):
    with only_own_rows("browser_keys", "browser_pairing_codes"):
        yield


@pytest.fixture
def person(rows):
    """Ein frisch angelegter Nutzer (eigener Name), danach wieder entfernt."""
    name = f"bk-{uuid.uuid4().hex[:8]}"
    user_id = users.create(name, "pw-123456", "user")
    try:
        yield {"user_id": user_id, "username": name}
    finally:
        users.delete(name)


def _issue(person, device="Chrome"):
    return keys.issue_key(user_id=person["user_id"], device_name=device)


def _plain(issued) -> str:
    """Klartext-Schlüssel eines frisch ausgestellten Browser-Schlüssels (nur hier im Test)."""
    return getattr(issued, "key")


def test_roundtrip_issue_verify(person):
    issued = _issue(person, "Chrome auf Linux")
    plain = _plain(issued)
    assert plain.startswith("hhb_") and issued.key_id == plain[4:20] and len(issued.key_id) == 16
    assert plain[20] == "_" and len(plain) == 4 + 16 + 1 + 43 and issued.device_name == "Chrome auf Linux"
    ident = keys.verify_key(plain)
    assert ident is not None
    assert (ident.user_id, ident.username, ident.key_id, ident.device_name) == (
        person["user_id"], person["username"], issued.key_id, "Chrome auf Linux")


def test_schluessel_nur_als_digest_gespeichert(person):
    issued = _issue(person)
    with db() as conn:
        row = conn.execute("SELECT * FROM browser_keys WHERE key_id = ?", (issued.key_id,)).fetchone()
    assert _plain(issued) not in "|".join(str(v) for v in tuple(row)) and len(row["key_hmac"]) == 64
    assert row["username"] == person["username"] and row["revoked_at"] is None


def test_zwei_schluessel_sind_verschieden(person):
    a, b = _issue(person), _issue(person)
    assert _plain(a) != _plain(b) and a.key_id != b.key_id
    assert keys.verify_key(_plain(a)).key_id == a.key_id and keys.verify_key(_plain(b)).key_id == b.key_id


def test_widerrufen_401(person):
    issued = _issue(person)
    assert keys.verify_key(_plain(issued)) is not None
    assert keys.revoke_key(user_id=person["user_id"], key_id=issued.key_id) is True
    assert keys.verify_key(_plain(issued)) is None
    assert keys.revoke_key(user_id=person["user_id"], key_id=issued.key_id) is False      # schon weg


def test_falscher_oder_veraenderter_key_none(person):
    issued = _issue(person)
    plain = _plain(issued)
    tampered = plain[:-1] + ("X" if plain[-1] != "X" else "Y")
    for bad in (tampered, "hhb_", "hhb_deadbeefdeadbeef_" + "a" * 43, plain + "x", plain[:-1], "", "hhk_" + plain[4:],
                "hhb_" + issued.key_id.upper() + plain[20:], plain.replace("hhb_", "hhb-", 1), "x" * 500):
        assert keys.verify_key(bad) is None, bad
    assert keys.verify_key(None) is None  # type: ignore[arg-type]
    assert keys.verify_key(plain) is not None


def test_nutzer_geloescht_dann_none(person):
    plain = _plain(_issue(person))
    assert keys.verify_key(plain) is not None
    users.delete(person["username"])
    assert keys.verify_key(plain) is None


def test_nutzer_umbenannt_dann_none(person):
    plain = _plain(_issue(person))
    with users._locked_users() as all_users:                       # Umbenennen: gleiche ID, anderer Name
        all_users[person["username"] + "-neu"] = all_users.pop(person["username"])
    try:
        assert keys.verify_key(plain) is None
    finally:
        users.delete(person["username"] + "-neu")


def test_namensvetter_mit_neuer_id_none(person):
    """Gelöscht und gleichnamig neu angelegt: andere feste ID → der alte Schlüssel gilt nicht für den Neuen."""
    plain = _plain(_issue(person))
    users.delete(person["username"])
    users.create(person["username"], "pw-123456", "user")
    assert keys.verify_key(plain) is None


def test_issue_fuer_unbekannten_nutzer_abgelehnt(rows):
    with pytest.raises(ValueError):
        keys.issue_key(user_id="gibt-es-nicht", device_name="Chrome")


def test_revoke_nur_eigene(person, rows):
    other_name = f"bk-{uuid.uuid4().hex[:8]}"
    other_id = users.create(other_name, "pw-123456", "user")
    try:
        issued = _issue(person)
        assert keys.revoke_key(user_id=other_id, key_id=issued.key_id) is False
        assert keys.verify_key(_plain(issued)) is not None                  # bleibt gültig
        assert keys.revoke_key(user_id=person["user_id"], key_id="0" * 16) is False
        assert keys.revoke_key(user_id=person["user_id"], key_id=issued.key_id) is True
    finally:
        users.delete(other_name)


def test_list_keys_nur_eigene_ohne_digest_ohne_widerrufene(person, rows):
    other_name = f"bk-{uuid.uuid4().hex[:8]}"
    other_id = users.create(other_name, "pw-123456", "user")
    try:
        a, b = _issue(person, "A"), _issue(person, "B")
        keys.issue_key(user_id=other_id, device_name="Fremd")
        keys.revoke_key(user_id=person["user_id"], key_id=b.key_id)
        listed = keys.list_keys(person["user_id"])
        assert [k["key_id"] for k in listed] == [a.key_id]
        assert set(listed[0]) == {"key_id", "device_name", "created_at", "last_seen_at"}
        assert _plain(a) not in repr(listed) and "hmac" not in repr(listed)
        assert [k["device_name"] for k in keys.list_keys(other_id)] == ["Fremd"]
    finally:
        users.delete(other_name)


def test_last_seen_hoechstens_alle_60_sekunden(person, monkeypatch):
    plain = _plain(_issue(person))
    t0 = datetime.now(UTC)
    monkeypatch.setattr(keys, "_utcnow", lambda: t0)
    assert keys.list_keys(person["user_id"])[0]["last_seen_at"] is None
    keys.verify_key(plain)
    first = keys.list_keys(person["user_id"])[0]["last_seen_at"]
    assert first is not None
    monkeypatch.setattr(keys, "_utcnow", lambda: t0 + timedelta(seconds=30))
    keys.verify_key(plain)
    assert keys.list_keys(person["user_id"])[0]["last_seen_at"] == first              # innerhalb 60 s unverändert
    monkeypatch.setattr(keys, "_utcnow", lambda: t0 + timedelta(seconds=61))
    keys.verify_key(plain)
    assert keys.list_keys(person["user_id"])[0]["last_seen_at"] > first               # danach aktualisiert


def test_gekoppelt_ueber_code_ende_zu_ende(person):
    created = pairing.create_code(user_id=person["user_id"])
    redeemed = pairing.redeem_code(created.code, device_name="Chrome auf Mac")
    issued = keys.issue_key(user_id=redeemed.user_id, device_name=redeemed.device_name)
    assert keys.verify_key(_plain(issued)).username == person["username"]


# --- Abweisung an normalen Routen ---------------------------------------------------------------------------------

def _hhb(person) -> dict:
    return {"Authorization": f"Bearer {_plain(_issue(person))}"}


@pytest.mark.parametrize("method,path,body", [
    ("GET", "/api/auth/me", None),
    ("GET", "/api/access/me", None),
    ("GET", "/api/users", None),
    ("PATCH", "/api/users/me/password", {"current_password": "pw-123456", "new_password": "neues-passwort-123"}),
    ("POST", "/api/auth/apikeys", {"name": "x"}),
    ("GET", "/api/auth/apikeys", None),
    ("GET", "/api/agents", None),
])
def test_hhb_an_normalen_routen_401(client, person, method, path, body):
    r = client.request(method, path, headers=_hhb(person), json=body)
    assert r.status_code == 401, (path, r.status_code, r.text)
    assert r.json()["detail"]["code"] == "invalid_token"


def test_hhb_als_query_token_401(client, person):
    plain = _plain(_issue(person))
    assert client.get("/api/credentials", params={"token": plain}).status_code == 401


def test_hhb_an_vault_route_nie_ohne_pin(client, person):
    """vault/gate.py:_is_api_key lässt nur hhk_ ohne PIN durch; hhb_ muss an der Tresor-Route 401 sein (nicht 200, nicht 423)."""
    r = client.get("/api/credentials", headers=_hhb(person))
    assert r.status_code == 401 and r.json()["detail"]["code"] == "invalid_token"


def test_resolve_credential_weist_hhb_vor_der_weiterverarbeitung_ab(person, monkeypatch):
    """Gegenprobe-fähig: Selbst wenn `_decode` einen gültigen Nutzer lieferte, darf ein hhb_-Token nie zur Identität werden."""
    from fastapi import HTTPException

    from hydrahive.api.middleware import auth as auth_mod

    calls: list[str] = []
    monkeypatch.setattr(auth_mod, "_decode", lambda token: calls.append(token) or {"uid": person["user_id"], "sub": person["username"]})
    with pytest.raises(HTTPException) as err:
        resolve_credential(_plain(_issue(person)))
    assert err.value.status_code == 401 and err.value.detail["code"] == "invalid_token"
    assert calls == [], "hhb_ darf nicht einmal an die JWT-Prüfung gehen"
    assert resolve_credential("ein.normales.token").username == person["username"]      # Gegenprobe: ohne Präfix geht der Weg


# --- require_browser_key und Wächter ---------------------------------------------------------------------------------

def _mini_app() -> FastAPI:
    app = FastAPI()

    @app.get("/api/mini/status")
    def status(ident: Annotated[keys.BrowserIdentity, Depends(require_browser_key)]):
        return {"user": ident.username, "device": ident.device_name}
    return app


def test_require_browser_key_nur_mit_hhb(person):
    from fastapi.testclient import TestClient

    from hydrahive.api.middleware.auth import create_token

    c = TestClient(_mini_app())
    plain = _plain(_issue(person, "Mein Chrome"))
    ok = c.get("/api/mini/status", headers={"Authorization": f"Bearer {plain}"})
    assert ok.status_code == 200 and ok.json() == {"user": person["username"], "device": "Mein Chrome"}
    jwt_token = create_token(person["username"], "user", person["user_id"])
    for headers in ({}, {"Authorization": "Bearer "}, {"Authorization": f"Bearer {jwt_token}"}, {"Authorization": "Bearer hhb_kaputt"},
                    {"Authorization": "Bearer hhk_deadbeefdeadbeef_" + "a" * 43}, {"Authorization": f"Basic {plain}"}):
        r = c.get("/api/mini/status", headers=headers)
        assert r.status_code == 401 and r.json()["detail"]["code"] == "invalid_token", headers


def test_require_browser_key_widerrufen_401(person):
    from fastapi.testclient import TestClient

    c = TestClient(_mini_app())
    issued = _issue(person)
    h = {"Authorization": f"Bearer {_plain(issued)}"}
    assert c.get("/api/mini/status", headers=h).status_code == 200
    keys.revoke_key(user_id=person["user_id"], key_id=issued.key_id)
    assert c.get("/api/mini/status", headers=h).status_code == 401


def test_praefix_konstante():
    assert BROWSER_KEY_PREFIX == "hhb_" and BROWSER_KEY_PREFIX != "hhk_"


def test_waechter_kennt_require_browser_key():
    assert require_browser_key in auth_guard.CORE_AUTH_CALLS
    assert auth_guard.unguarded(_mini_app()) == []                                 # mit require_browser_key gilt die Route als geschützt


def test_waechter_gegenprobe_ohne_eintrag_waere_die_route_offen(monkeypatch):
    monkeypatch.setattr(auth_guard, "CORE_AUTH_CALLS", auth_guard.CORE_AUTH_CALLS - {require_browser_key})
    assert auth_guard.unguarded(_mini_app()) == [("GET", "/api/mini/status")]


def _routes_with_browser_key(app) -> set[tuple[str, str]]:
    def walk(dep, depth=0) -> bool:
        if dep is None or depth > auth_guard.MAX_DEPTH:
            return False
        return any(sub.call is require_browser_key or walk(sub, depth + 1) for sub in dep.dependencies)
    found: set[tuple[str, str]] = set()
    for route in app.routes:
        if hasattr(route, "dependant") and walk(route.dependant):
            found |= {(m, route.path) for m in (getattr(route, "methods", None) or ["WS"])}
    return found


def test_nur_browser_routen_nutzen_require_browser_key(client):
    from hydrahive.api import main
    assert _routes_with_browser_key(main.app) <= BROWSER_KEY_ROUTES
    # Gegenprobe: dieselbe Suche findet eine Route, die ihn benutzt
    assert _routes_with_browser_key(_mini_app()) == {("GET", "/api/mini/status")}
