"""Testseite: Status, Einmal-Ticket, Cookie, Prüfung für nginx (ziele/projekt-testumgebung.md §4, T3; Etappe E1a).

testuser = role 'user', admin = role 'admin' (conftest). Projekte entstehen über die echte API.
"""
from __future__ import annotations

import time

import pytest

from hydrahive.projects import preview_auth

COOKIE = preview_auth.COOKIE


@pytest.fixture(autouse=True)
def _clean(monkeypatch, request):
    # TestClient meldet die Adresse "testclient" (kein Heimnetz). Netzprüfung nur in den net_denied-Tests echt.
    if "netz" not in request.node.name:
        from hydrahive.projects import preview_access
        monkeypatch.setattr(preview_access, "browser_reachable", lambda _addr: True)
        monkeypatch.setattr(preview_access, "gate_allows", lambda _home, _peer: True)
    preview_auth.clear()
    from hydrahive.api.middleware import inbound_ratelimit
    if hasattr(inbound_ratelimit, "_hits"):
        inbound_ratelimit._hits.clear()
    yield
    preview_auth.clear()


def _project(client, admin_headers, members=None) -> str:
    body = {"name": "Testseite", "llm_model": "test/model", "members": members or []}
    r = client.post("/api/projects", headers=admin_headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _member(client, admin_headers, role="read") -> str:
    return _project(client, admin_headers, members=[{"username": "testuser", "role": role}])


def _login(client, headers, pid) -> str:
    """Ticket holen, einlösen, Cookie zurückgeben."""
    r = client.post(f"/api/projects/{pid}/preview/open", headers=headers)
    assert r.status_code == 200, r.text
    r = client.get("/api/project-preview/login", params={"t": r.json()["ticket"]}, follow_redirects=False)
    assert r.status_code == 303, r.text
    return r.cookies[COOKIE]


def _check(client, cookie):
    """So fragt nginx: nur das Cookie, keine Angabe zum Projekt (E1b, Projekt kommt aus dem Cookie)."""
    client.cookies.clear()
    return client.get("/api/project-preview/auth", cookies={COOKIE: cookie} if cookie else None)


def _port(client, headers, pid) -> int:
    return client.get(f"/api/projects/{pid}/preview", headers=headers).json()["port"]


# --- Status und Ticket: nur mit Leserecht ---------------------------------------------------------------

def test_status_liefert_port_und_running(client, admin_headers, auth_headers):
    pid = _member(client, admin_headers)
    r = client.get(f"/api/projects/{pid}/preview", headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert isinstance(body["port"], int) and body["running"] in (True, False)
    assert client.get(f"/api/projects/{pid}/preview", headers=auth_headers).json()["port"] == body["port"]


def test_status_trennt_dienst_und_browserzugang_netz(client, admin_headers, auth_headers):
    """T08: ``running`` (Dienst antwortet) und ``browser_reachable`` (Zugangs-Modus+Adresse) sind getrennte Felder.
    Der FastAPI-TestClient meldet seine Adresse als „testclient“ (kein echtes Heimnetz) – im Standard „privat“ also
    nicht erreichbar; im Modus „öffentlich“ ist jede Adresse erreichbar."""
    pid = _member(client, admin_headers)
    body = client.get(f"/api/projects/{pid}/preview", headers=auth_headers).json()
    assert body["access"] == "private"
    assert isinstance(body["proxy_port"], int) and body["proxy_port"] == 8445
    assert body["browser_reachable"] is False

    from hydrahive.settings import overrides
    overrides.set_override("preview_public", "1")
    body2 = client.get(f"/api/projects/{pid}/preview", headers=auth_headers).json()
    assert body2["access"] == "public" and body2["browser_reachable"] is True
    overrides.clear_override("preview_public")


def test_status_ohne_mitgliedschaft_403(client, admin_headers, auth_headers):
    pid = _project(client, admin_headers)
    assert client.get(f"/api/projects/{pid}/preview", headers=auth_headers).status_code == 403
    assert client.post(f"/api/projects/{pid}/preview/open", headers=auth_headers).status_code == 403


def test_status_ohne_login_401(client, admin_headers):
    pid = _project(client, admin_headers)
    assert client.get(f"/api/projects/{pid}/preview").status_code == 401
    assert client.post(f"/api/projects/{pid}/preview/open").status_code == 401


def test_unbekanntes_projekt_404(client, auth_headers):
    assert client.get("/api/projects/gibt-es-nicht/preview", headers=auth_headers).status_code == 404


# --- T3: Durchreiche ---------------------------------------------------------------------------------------

def test_ohne_cookie_401(client, admin_headers):
    _project(client, admin_headers)
    assert _check(client, None).status_code == 401


def test_mit_cookie_200_und_port(client, admin_headers, auth_headers):
    pid = _member(client, admin_headers)
    port = client.get(f"/api/projects/{pid}/preview", headers=auth_headers).json()["port"]
    cookie = _login(client, auth_headers, pid)
    r = _check(client, cookie)
    assert r.status_code == 200 and r.headers["X-Preview-Port"] == str(port)


def test_cookie_von_x_oeffnet_y_nicht(client, admin_headers, auth_headers):
    """Mit dem Cookie von X nennt /auth den Port von X – nie den von Y, auch wenn der Browser Y angibt."""
    x, y = _member(client, admin_headers), _member(client, admin_headers)
    port_x, port_y = _port(client, auth_headers, x), _port(client, auth_headers, y)
    assert port_x != port_y
    cookie_x = _login(client, auth_headers, x)
    for extra in ({}, {"X-Preview-Project": y}, {"X-Preview-Port": str(port_y)}):
        client.cookies.clear()
        r = client.get("/api/project-preview/auth", cookies={COOKIE: cookie_x}, headers=extra)
        assert r.status_code == 200 and r.headers["X-Preview-Port"] == str(port_x)


def test_umgeschriebenes_projekt_im_cookie_scheitert_an_der_signatur(client, admin_headers, auth_headers):
    import base64
    import json
    x, y = _member(client, admin_headers), _member(client, admin_headers)
    body, sig = _login(client, auth_headers, x).split(".")
    data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    data["pid"] = y
    forged = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()
    assert _check(client, f"{forged}.{sig}").status_code == 401


def test_zuletzt_geoeffnetes_projekt_gilt(client, admin_headers, auth_headers):
    """Bekannte Grenze: ein Cookie pro Browser – das zuletzt geöffnete Projekt gewinnt."""
    x, y = _member(client, admin_headers), _member(client, admin_headers)
    _login(client, auth_headers, x)
    cookie_y = _login(client, auth_headers, y)
    assert _check(client, cookie_y).headers["X-Preview-Port"] == str(_port(client, auth_headers, y))


def test_login_leitet_relativ_auf_die_wurzel(client, admin_headers, auth_headers):
    """Relative Weiterleitung: der Browser bleibt auf dem Port der Durchreiche (8445), nicht auf HydraHive."""
    pid = _member(client, admin_headers)
    ticket = client.post(f"/api/projects/{pid}/preview/open", headers=auth_headers).json()["ticket"]
    r = client.get("/api/project-preview/login", params={"t": ticket}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"


def test_cookie_ist_httponly_und_secure(client, admin_headers, auth_headers):
    pid = _member(client, admin_headers)
    r = client.post(f"/api/projects/{pid}/preview/open", headers=auth_headers)
    r = client.get("/api/project-preview/login", params={"t": r.json()["ticket"]}, follow_redirects=False)
    header = r.headers["set-cookie"].lower()
    assert "httponly" in header and "secure" in header


def test_ticket_nur_einmal(client, admin_headers, auth_headers):
    pid = _member(client, admin_headers)
    ticket = client.post(f"/api/projects/{pid}/preview/open", headers=auth_headers).json()["ticket"]
    assert client.get("/api/project-preview/login", params={"t": ticket}, follow_redirects=False).status_code == 303
    assert client.get("/api/project-preview/login", params={"t": ticket}, follow_redirects=False).status_code == 401


def test_abgelaufenes_ticket_abgelehnt(client, admin_headers, auth_headers, monkeypatch):
    pid = _member(client, admin_headers)
    ticket = client.post(f"/api/projects/{pid}/preview/open", headers=auth_headers).json()["ticket"]
    real = time.time
    monkeypatch.setattr(preview_auth.time, "time", lambda: real() + preview_auth.TICKET_TTL + 1)
    assert client.get("/api/project-preview/login", params={"t": ticket}, follow_redirects=False).status_code == 401


def test_gefaelschtes_ticket_abgelehnt(client):
    assert client.get("/api/project-preview/login", params={"t": "erfunden"}, follow_redirects=False).status_code == 401


def test_gefaelschtes_cookie_abgelehnt(client, admin_headers, auth_headers):
    x, y = _member(client, admin_headers), _member(client, admin_headers)
    body, sig = _login(client, auth_headers, x).split(".")
    other_body = preview_auth.issue_cookie("u", y).split(".")[0]
    assert _check(client, f"{other_body}.{sig}").status_code == 401      # fremder Inhalt, alte Signatur
    assert _check(client, f"{body}.AAAA").status_code == 401


def test_abgelaufenes_cookie_abgelehnt(client, admin_headers, auth_headers, monkeypatch):
    pid = _member(client, admin_headers)
    cookie = _login(client, auth_headers, pid)
    real = time.time
    monkeypatch.setattr(preview_auth.time, "time", lambda: real() + preview_auth.MAX_AGE + 1)
    assert _check(client, cookie).status_code == 401


def test_entzogene_mitgliedschaft_sperrt_sofort(client, admin_headers, auth_headers):
    pid = _member(client, admin_headers)
    cookie = _login(client, auth_headers, pid)
    r = client.patch(f"/api/projects/{pid}", headers=admin_headers, json={"members": []})
    assert r.status_code == 200, r.text
    assert _check(client, cookie).status_code == 401


def test_ticket_eines_nicht_mitglieds_wird_beim_einloesen_abgelehnt(client, admin_headers, auth_headers):
    pid = _member(client, admin_headers)
    ticket = client.post(f"/api/projects/{pid}/preview/open", headers=auth_headers).json()["ticket"]
    client.patch(f"/api/projects/{pid}", headers=admin_headers, json={"members": []})
    assert client.get("/api/project-preview/login", params={"t": ticket}, follow_redirects=False).status_code == 401


# --- T3: Cookie öffnet keine HydraHive-API -------------------------------------------------------------------

@pytest.mark.parametrize("path", ["/api/projects", "/api/auth/me", "/api/sessions"])
def test_cookie_oeffnet_keine_api(client, admin_headers, auth_headers, path):
    pid = _member(client, admin_headers)
    cookie = _login(client, auth_headers, pid)
    client.cookies.clear()
    assert client.get(path, cookies={COOKIE: cookie}).status_code == 401
    assert client.get(path, headers={"Authorization": f"Bearer {cookie}"}).status_code == 401
    assert client.get(f"/api/projects/{pid}/preview", cookies={COOKIE: cookie}).status_code == 401


def test_cookie_schluessel_ist_zweckgebunden():
    from hydrahive.settings import settings
    assert preview_auth._key() != settings.secret_key.encode()


def test_netz_privat_fremde_adresse_auth_und_login_abgelehnt(client, admin_headers, auth_headers):
    """E2/T07: im Modus privat liefert /auth und /login für eine fremde Adresse 401 + X-Preview-Reason net_denied –
    ohne das Ticket zu verbrauchen. TestClient-Adresse „testclient“ ist kein Heimnetz."""
    pid = _member(client, admin_headers)
    ticket = client.post(f"/api/projects/{pid}/preview/open", headers=auth_headers).json()["ticket"]
    r = client.get("/api/project-preview/login", params={"t": ticket}, follow_redirects=False)
    assert r.status_code == 401 and r.headers["X-Preview-Reason"] == "net_denied"
    client.cookies.clear()
    r = client.get("/api/project-preview/auth", cookies={COOKIE: "egal"})
    assert r.status_code == 401 and r.headers["X-Preview-Reason"] == "net_denied"

    from hydrahive.settings import overrides
    overrides.set_override("preview_public", "1")
    try:
        r = client.get("/api/project-preview/login", params={"t": ticket}, follow_redirects=False)
        assert r.status_code == 303                       # Ticket war beim net_denied nicht verbraucht
    finally:
        overrides.clear_override("preview_public")


@pytest.mark.parametrize("headers", [{"X-Forwarded-For": "192.168.1.5"}, {"X-HH-Preview-Home": "1"},
                                     {"X-HH-Preview-Home": "1", "X-Forwarded-For": "127.0.0.1"}])
def test_netz_kopfzeilen_vom_fremden_absender_zaehlen_nicht(client, admin_headers, auth_headers, headers):
    """Review #904 B1: Wer das Backend direkt erreicht (TestClient-Adresse „testclient“ = kein Heimnetz), kann sich
    weder per X-Forwarded-For noch per X-HH-Preview-Home ins Heimnetz mogeln."""
    pid = _member(client, admin_headers)
    ticket = client.post(f"/api/projects/{pid}/preview/open", headers=auth_headers).json()["ticket"]
    r = client.get("/api/project-preview/login", params={"t": ticket}, headers=headers, follow_redirects=False)
    assert r.status_code == 401 and r.headers["X-Preview-Reason"] == "net_denied"


def test_doppeltes_cookie_abgelehnt(client, admin_headers, auth_headers):
    """Review #904 B3: zwei hh_project_preview-Werte → 401, egal welcher gültig ist."""
    pid = _member(client, admin_headers)
    cookie = _login(client, auth_headers, pid)
    client.cookies.clear()
    for raw in (f"{COOKIE}=; {COOKIE}={cookie}", f"{COOKIE}={cookie}; {COOKIE}=JUNK"):
        r = client.get("/api/project-preview/auth", headers={"Cookie": raw})
        assert r.status_code == 401 and r.headers["X-Preview-Reason"] == "session_missing"
    r = client.get("/api/project-preview/auth", headers={"Cookie": f"anderes=1; {COOKIE}={cookie}"})
    assert r.status_code == 200
