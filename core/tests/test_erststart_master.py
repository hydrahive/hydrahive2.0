"""Erststart-Assistent E3 (docs/specs/erststart-assistent.md): Master mit dem eingerichteten Standardmodell.

Kein LLM → kein Master. Standardmodell gesetzt → fehlender Master des handelnden Admins wird nachgezogen, mit genau
diesem Modell. Ein vorhandener Master behält sein Modell. Der Buddy rät ebenfalls kein Modell mehr.
"""
from __future__ import annotations

import inspect
import json

import pytest

from hydrahive.agents import bootstrap, config as agent_config
from hydrahive.settings import settings

USER = "erststart-master-user"


def _masters(user: str) -> list[dict]:
    return [a for a in agent_config.list_by_owner(user) if a.get("type") == "master"]


def _drop_masters(user: str) -> None:
    for a in agent_config.list_by_owner(user):
        if a.get("type") == "master":
            agent_config.delete(a["id"])


def _buddies(user: str) -> list[dict]:
    return [a for a in agent_config.list_by_owner(user) if a.get("is_buddy")]


def _drop_buddies(user: str) -> None:
    for a in _buddies(user):
        agent_config.delete(a["id"])


@pytest.fixture(autouse=True)
def _isolate():
    path = settings.llm_config
    before = path.read_bytes() if path.exists() else None
    _drop_masters(USER)
    yield
    _drop_masters(USER)
    if before is None:
        path.unlink(missing_ok=True)
    else:
        path.write_bytes(before)


def _write(cfg: dict | None) -> None:
    if cfg is None:
        settings.llm_config.unlink(missing_ok=True)
    else:
        settings.llm_config.write_text(json.dumps(cfg))


def test_kein_llm_kein_master():
    _write(None)
    assert bootstrap.ensure_master(USER) == {}
    assert _masters(USER) == []


def test_provider_ohne_standardmodell_kein_master():
    _write({"providers": [{"id": "openrouter", "name": "OR", "api_key": "k", "models": []}], "default_model": ""})
    assert bootstrap.ensure_master(USER) == {}
    assert _masters(USER) == []


def test_llm_gesetzt_master_mit_diesem_modell():
    _write({"providers": [], "default_model": "claude-haiku-4-5"})
    agent = bootstrap.ensure_master(USER)
    assert agent and agent["llm_model"] == "claude-haiku-4-5"
    assert [m["llm_model"] for m in _masters(USER)] == ["claude-haiku-4-5"]


def test_vorhandener_master_bleibt_unveraendert():
    _write({"providers": [], "default_model": "claude-haiku-4-5"})
    first = bootstrap.ensure_master(USER)
    _write({"providers": [], "default_model": "claude-opus-4-8"})
    again = bootstrap.ensure_master(USER)
    assert again["id"] == first["id"]
    assert agent_config.get(first["id"])["llm_model"] == "claude-haiku-4-5"
    assert len(_masters(USER)) == 1


def test_kein_festes_modell_mehr_in_ensure_master():
    assert "claude-sonnet-4-6" not in inspect.getsource(bootstrap.ensure_master)


# --- Nachziehen über die LLM-Routen (handelnder Admin = "admin") ---------------------------------------------

@pytest.fixture
def admin_ohne_master():
    """Admin-Master(s) zur Seite legen und danach wiederherstellen (Test-Agent aus conftest gehört admin)."""
    from hydrahive.agents._config_utils import save_atomic
    from hydrahive.agents._paths import config_path
    saved = _masters("admin")
    _drop_masters("admin")
    yield
    _drop_masters("admin")
    for a in saved:
        config_path(a["id"]).parent.mkdir(parents=True, exist_ok=True)
        save_atomic(config_path(a["id"]), a)


def test_put_default_chat_zieht_fehlenden_master_nach(client, admin_headers, admin_ohne_master):
    _write({"providers": [], "default_model": ""})
    assert _masters("admin") == []
    r = client.put("/api/llm/default/chat", headers=admin_headers, json={"model": "claude-haiku-4-5"})
    assert r.status_code == 200, r.text
    assert [m["llm_model"] for m in _masters("admin")] == ["claude-haiku-4-5"]


def test_put_default_chat_laesst_vorhandenen_master_in_ruhe(client, admin_headers, admin_ohne_master):
    _write({"providers": [], "default_model": "claude-haiku-4-5"})
    master = bootstrap.ensure_master("admin")
    r = client.put("/api/llm/default/chat", headers=admin_headers, json={"model": "claude-opus-4-8"})
    assert r.status_code == 200
    assert [m["id"] for m in _masters("admin")] == [master["id"]]
    assert agent_config.get(master["id"])["llm_model"] == "claude-haiku-4-5"


def test_put_default_anderer_zweck_legt_keinen_master_an(client, admin_headers, admin_ohne_master):
    _write({"providers": [], "default_model": ""})
    assert client.put("/api/llm/default/lessons", headers=admin_headers, json={"model": "off"}).status_code == 200
    assert _masters("admin") == []


def test_put_llm_mit_erstem_provider_zieht_master_nach(client, admin_headers, admin_ohne_master):
    _write(None)
    body = {"providers": [{"id": "anthropic", "name": "Anthropic", "api_key": "sk-ant-x", "models": []}],
            "default_model": "claude-haiku-4-5"}
    r = client.put("/api/llm", headers=admin_headers, json=body)
    assert r.status_code == 200, r.text
    assert [m["llm_model"] for m in _masters("admin")] == ["claude-haiku-4-5"]


def test_put_llm_ohne_standardmodell_legt_keinen_master_an(client, admin_headers, admin_ohne_master):
    _write(None)
    body = {"providers": [{"id": "anthropic", "name": "Anthropic", "api_key": "sk-ant-x", "models": []}],
            "default_model": ""}
    assert client.put("/api/llm", headers=admin_headers, json=body).status_code == 200
    assert _masters("admin") == []


def test_fehler_beim_nachziehen_bricht_speichern_nicht_ab(client, admin_headers, admin_ohne_master, monkeypatch):
    def boom(_user):
        raise RuntimeError("kaputt")
    monkeypatch.setattr(bootstrap, "ensure_master", boom)
    _write({"providers": [], "default_model": ""})
    r = client.put("/api/llm/default/chat", headers=admin_headers, json={"model": "claude-haiku-4-5"})
    assert r.status_code == 200
    assert json.loads(settings.llm_config.read_text())["default_model"] == "claude-haiku-4-5"


# --- Buddy-Fallback (buddy/__init__.py) ----------------------------------------------------------------------

def test_buddy_ohne_llm_raet_kein_modell(client, auth_headers):
    # Andere Buddy-Tests legen für „testuser“ (den Nutzer von auth_headers) schon einen Buddy an; je nach
    # Verteilung der Tests auf die xdist-Worker lief dieser Test dahinter und bekam 200 statt 409. Eigener Zustand:
    # Nur Buddys löschen: der Test-Agent der Sitzung (auch ein Master von testuser) wird von anderen Tests gebraucht.
    _drop_buddies("testuser")
    _write(None)
    from hydrahive.buddy import BuddyNoModel, get_or_create_buddy
    with pytest.raises(BuddyNoModel):
        get_or_create_buddy(USER)
    assert _masters(USER) == []
    r = client.get("/api/buddy/state", headers=auth_headers)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "llm_not_configured"
    assert _buddies("testuser") == []


def test_buddy_mit_standardmodell_nimmt_es():
    _write({"providers": [], "default_model": "claude-haiku-4-5"})
    from hydrahive.buddy import get_or_create_buddy
    assert get_or_create_buddy(USER)["model"] == "claude-haiku-4-5"


def test_buddy_ohne_festes_ersatzmodell():
    import hydrahive.buddy as buddy
    assert "claude-sonnet-4-6" not in inspect.getsource(buddy.get_or_create_buddy)
