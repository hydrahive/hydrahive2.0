"""Erststart-Assistent E1/E2 (docs/specs/erststart-assistent.md): Status-Endpunkt und „Übersprungen“ pro Nutzer."""
from __future__ import annotations

import inspect
import json

import pytest

from hydrahive.settings import settings

STATUS = "/api/setup/status"
SKIP = "/api/setup/skip"


@pytest.fixture(autouse=True)
def _restore_state():
    """llm.json und die Einstellungen der Test-Nutzer gehören der ganzen Sitzung: danach alten Stand zurück."""
    from hydrahive.db import user_preferences
    path = settings.llm_config
    before = path.read_bytes() if path.exists() else None
    yield
    if before is None:
        path.unlink(missing_ok=True)
    else:
        path.write_bytes(before)
    for user in ("admin", "testuser"):
        user_preferences.patch(user, {"setup_skipped": False})


def _write(cfg: dict | None) -> None:
    path = settings.llm_config
    if cfg is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(json.dumps(cfg))


_PROVIDER = {"id": "openrouter", "name": "OpenRouter", "api_key": "k", "models": []}


@pytest.mark.parametrize(("cfg", "reason"), [
    (None, "llm_no_config"),
    ({"providers": [_PROVIDER], "default_model": ""}, "llm_no_model"),
    ({"providers": [], "default_model": "openrouter/x"}, "llm_no_provider"),
])
def test_status_nicht_bereit_mit_grund(client, admin_headers, cfg, reason):
    _write(cfg)
    r = client.get(STATUS, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json() == {"llm_ready": False, "reason": reason, "is_admin": True, "skipped": False}


def test_status_bereit(client, admin_headers):
    _write({"providers": [_PROVIDER], "default_model": "openrouter/x"})
    r = client.get(STATUS, headers=admin_headers)
    assert r.status_code == 200
    assert r.json() == {"llm_ready": True, "reason": None, "is_admin": True, "skipped": False}


def test_status_kaputte_llm_json_gilt_als_keine_konfiguration(client, admin_headers):
    settings.llm_config.write_text("{kein json")
    body = client.get(STATUS, headers=admin_headers).json()
    assert body["llm_ready"] is False and body["reason"] == "llm_no_config"


def test_status_nicht_admin(client, auth_headers):
    _write(None)
    body = client.get(STATUS, headers=auth_headers).json()
    assert body == {"llm_ready": False, "reason": "llm_no_config", "is_admin": False, "skipped": False}


def test_status_braucht_anmeldung(client):
    assert client.get(STATUS).status_code == 401


def test_status_nutzt_check_llm_configured_statt_eigener_logik():
    """Die Prüflogik steht nur in _system_checks.check_llm_configured – der Router liest weder llm.json noch Felder."""
    from hydrahive.api.routes import setup
    src = inspect.getsource(setup)
    assert "check_llm_configured()" in src
    assert "settings.llm_config" not in src and "load_config" not in src and '"default_model"' not in src


def test_skip_setzen_und_zuruecksetzen(client, admin_headers):
    _write(None)
    r = client.put(SKIP, headers=admin_headers, json={"skipped": True})
    assert r.status_code == 200, r.text
    assert r.json()["skipped"] is True
    assert client.get(STATUS, headers=admin_headers).json()["skipped"] is True

    r = client.put(SKIP, headers=admin_headers, json={"skipped": False})
    assert r.status_code == 200 and r.json()["skipped"] is False
    assert client.get(STATUS, headers=admin_headers).json()["skipped"] is False


def test_skip_ohne_body_heisst_uebersprungen(client, admin_headers):
    assert client.put(SKIP, headers=admin_headers, json={}).json()["skipped"] is True


def test_skip_gilt_pro_nutzer(client, admin_headers, auth_headers):
    client.put(SKIP, headers=admin_headers, json={"skipped": True})
    assert client.get(STATUS, headers=auth_headers).json()["skipped"] is False


def test_skip_liegt_in_den_nutzer_einstellungen():
    """Gespeichert im vorhandenen Speicher user_preferences, keine neue Tabelle."""
    from hydrahive.db import user_preferences
    user_preferences.patch("admin", {"setup_skipped": True})
    assert user_preferences.get("admin")["setup_skipped"] is True
    user_preferences.patch("admin", {"setup_skipped": "ja"})            # nur echtes True zählt
    assert user_preferences.get("admin")["setup_skipped"] is False


def test_skip_nur_fuer_admins(client, auth_headers):
    r = client.put(SKIP, headers=auth_headers, json={"skipped": True})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "admin_only"


def test_skip_lehnt_unbekannte_felder_ab(client, admin_headers):
    assert client.put(SKIP, headers=admin_headers, json={"skipped": True, "x": 1}).status_code == 422
