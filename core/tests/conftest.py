"""Gemeinsame Test-Fixtures und Hilfsfunktionen für alle HydraHive2-Tests."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Isolation: Die Suite darf NIE das echte Daten-/Config-Verzeichnis anfassen.
# Muss vor jedem hydrahive-Import laufen, deshalb ganz oben. Details und der
# Befund vom 26.09.2026 stehen in tests/_isolation.py.
# ---------------------------------------------------------------------------
from tests import _isolation  # noqa: E402
from tests._isolation import (  # noqa: E402, F401 — pytest-Hooks, über conftest registriert
    pytest_collection_finish,
    pytest_configure,
    pytest_runtest_call,
    pytest_runtest_setup,
    pytest_unconfigure,
)

_isolation.isolate_env()
_TEST_ROOT = _isolation.TEST_ROOT

from fastapi.testclient import TestClient  # noqa: E402
from httpx import Response  # noqa: E402


# ---------------------------------------------------------------------------
# FastAPI-Fehlerformat
# Alle API-Fehler haben die Form: {"detail": {"code": "...", "params": {}}}
# Zugriff: error_code(response) == "invalid_credentials"
# ---------------------------------------------------------------------------

def error_code(response: Response) -> str:
    """Gibt den code-String aus einer FastAPI-Fehlerantwort zurück."""
    return response.json()["detail"]["code"]


def error_params(response: Response) -> dict:
    """Gibt die params aus einer FastAPI-Fehlerantwort zurück."""
    return response.json()["detail"].get("params", {})


# ---------------------------------------------------------------------------
# Auth-Hilfsfunktion
# ---------------------------------------------------------------------------

def bearer(token: str) -> dict:
    """Gibt einen Authorization-Header zurück."""
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# API-Integration-Test-Setup
# Session-scoped autouse: legt einmalig Tmp-Dir + Test-User + Test-Agent an,
# setzt HH_*-Env-Vars. Andere Tests (memory/crystallize/etc.) nutzen eigene
# tmp_path + monkeypatch — die Env-Vars stören dort nicht weil das Modul
# settings cached_property nutzt und seine Pfade selbst per monkeypatch
# überschrieben werden.
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session", autouse=True)
def setup_test_env():
    """Setup test environment with temporary directories."""
    # Pfade kommen aus dem Isolations-Block oben (gesetzt vor dem Einsammeln).
    # Hier NICHT neu umbiegen: settings hat die Werte ggf. schon gecacht.
    tmp_path = _TEST_ROOT

    os.environ["HH_SECRET_KEY"] = "test-secret-key-for-jwt-signing"
    os.environ["HH_DISCORD_ENABLED"] = "0"
    os.environ["HH_WA_ENABLED"] = "0"
    os.environ["HH_AGENTLINK_URL"] = ""
    os.environ["HH_PG_MIRROR_DSN"] = ""

    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "agents").mkdir(parents=True, exist_ok=True)

    users_file = tmp_path / "config" / "users.json"
    import bcrypt
    password_hash = bcrypt.hashpw(b"testpass123", bcrypt.gensalt()).decode("ascii")
    users = {
        "testuser": {"password_hash": password_hash, "role": "user"},
        "admin": {"password_hash": password_hash, "role": "admin"},
    }
    users_file.write_text(json.dumps(users, indent=2))

    agent_id = "test-agent-001"
    agent_dir = tmp_path / "data" / "agents" / agent_id
    agent_dir.mkdir(parents=True, exist_ok=True)
    agent_config = {
        "id": agent_id,
        "name": "Test Agent",
        "type": "master",
        "owner": "admin",
        "llm_model": "claude-3-7-sonnet-20250219",
        "tools": [],
        "temperature": 0.7,
        "max_tokens": 4096,
        "thinking_budget": 10000,
        "created_at": "2026-01-01T00:00:00Z",
    }
    (agent_dir / "config.json").write_text(json.dumps(agent_config, indent=2))

    # Zweiter Agent, der testuser gehört. POST /api/sessions lässt seit dem
    # Fix zu 1b7e6d17 nur eigene Agenten (oder Projekt-Agenten) zu.
    user_agent_dir = tmp_path / "data" / "agents" / "test-agent-user"
    user_agent_dir.mkdir(parents=True, exist_ok=True)
    (user_agent_dir / "config.json").write_text(json.dumps(
        {**agent_config, "id": "test-agent-user", "name": "Test Agent (testuser)", "owner": "testuser"},
        indent=2,
    ))

    yield tmp_path


@pytest.fixture
def client(setup_test_env):
    """FastAPI TestClient with mocked lifespan to avoid full startup."""
    from contextlib import asynccontextmanager

    from fastapi import FastAPI

    from hydrahive.db import init_db

    init_db()

    @asynccontextmanager
    async def minimal_lifespan(app: FastAPI):
        from hydrahive.settings import settings
        settings.ensure_dirs()
        yield

    from hydrahive.api import main
    original_lifespan = main.app.router.lifespan_context
    main.app.router.lifespan_context = minimal_lifespan

    with TestClient(main.app) as test_client:
        yield test_client

    main.app.router.lifespan_context = original_lifespan


@pytest.fixture
def chat_default_model():
    """Setzt ein Standardmodell (Zweck chat) in der llm.json der Sitzung und stellt danach den alten Stand her.

    Buddy und Master werden seit dem Erststart-Assistenten (docs/specs/erststart-assistent.md E3) nur noch mit dem
    eingerichteten Standardmodell angelegt, nicht mehr mit einem festen Ersatzmodell. Tests, die einen Buddy brauchen,
    nutzen diese Fixture. Ohne Anbieter, damit nichts live nach Modellen fragt.
    """
    from hydrahive.settings import settings
    path = settings.llm_config
    before = path.read_bytes() if path.exists() else None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"providers": [], "default_model": "claude-sonnet-4-6"}))
    yield "claude-sonnet-4-6"
    if before is None:
        path.unlink(missing_ok=True)
    else:
        path.write_bytes(before)


@pytest.fixture
def auth_headers(client):
    """Returns valid auth headers with JWT token for testuser."""
    response = client.post("/api/auth/login", json={
        "username": "testuser",
        "password": "testpass123",
    })
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(client):
    """Returns valid auth headers with JWT token for admin."""
    response = client.post("/api/auth/login", json={
        "username": "admin",
        "password": "testpass123",
    })
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def make_module():
    """Factory: legt ein Fake-Modul-Verzeichnis (manifest + migration + backend) an."""
    def _make(modules_dir: Path, mid: str) -> Path:
        md = modules_dir / mid
        (md / "backend").mkdir(parents=True)
        (md / "migrations").mkdir()
        (md / "manifest.json").write_text('{"id":"%s","name":"X","version":"1.0.0"}' % mid)
        (md / "migrations" / "001_t.sql").write_text(f"CREATE TABLE module_{mid}_t (id INTEGER);")
        (md / "backend" / "__init__.py").write_text(
            "from fastapi import APIRouter\n"
            "def register(ctx):\n"
            "    r=APIRouter()\n"
            "    @r.get('/ping')\n"
            "    def ping(): return {'ok': True}\n"
            "    ctx.register_router(r)\n"
            "    ctx.register_migrations('migrations')\n"
        )
        return md
    return _make


@pytest.fixture
def mod_env(tmp_path, monkeypatch):
    """Isolierte Modul-Umgebung: frische DB + repointete Modul-Pfade.

    Umgeht den session-weiten settings-Freeze (cached_property): das autouse
    `setup_test_env` friert die Pfade einmalig ein, `monkeypatch.setenv` ist
    danach wirkungslos. Muster wie test_research_apis.py — direkt per setattr.
    `db()`/`init_db()` lesen `settings.sessions_db` pro Aufruf, daher landet die
    DB im tmp_path.
    """
    from hydrahive.settings import settings
    monkeypatch.setattr(settings, "sessions_db", tmp_path / "test.db", raising=False)
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data", raising=False)
    monkeypatch.setattr(settings, "modules_dir", tmp_path / "modules", raising=False)
    monkeypatch.setattr(settings, "base_dir", tmp_path / "repo", raising=False)
    monkeypatch.setattr(settings, "module_hub_cache", tmp_path / "hub", raising=False)
    (tmp_path / "data").mkdir()
    (tmp_path / "modules").mkdir()
    from hydrahive.db import init_db
    init_db()
    return tmp_path


@pytest.fixture(autouse=True)
def _reset_llm_registry():
    """Registry-Modell-Cache nach JEDEM Test leeren.

    Ein Registry-Test, der `list_models()` baut, lässt sonst seinen In-Memory-Cache
    stehen. Spätere modell-validierende Tests (z.B. Agent-Anlage in test_workspace_api)
    laufen dann über `_available_models()` → `registry.known_ids()` gegen diesen
    Leck-Cache und lehnen Modelle ab, die nicht drinstehen. Leeren stellt das
    Failopen-Verhalten (leerer Cache → durchwinken) für unbeteiligte Tests wieder her.
    """
    yield
    try:
        from hydrahive.llm import registry
        registry.invalidate()
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _no_real_local_voice(monkeypatch):
    """Lokale Sprach-Dienste (Whisper :10300, Piper :10200) in Tests nie echt anfragen.

    Die Registry nimmt `local/whisper` und `local/piper` nur auf, wenn der Dienst
    erreichbar ist. Ohne diesen Fake hinge das Ergebnis jedes Registry-Tests davon
    ab, ob auf der Maschine gerade die Voice-Container laufen — auf dem Server ja,
    in CI nein. Tests, die lokale Modelle brauchen, setzen `_reachable` selbst.
    """
    try:
        from hydrahive.llm import local_voice
    except Exception:
        yield
        return
    monkeypatch.setattr(local_voice, "_reachable", lambda host, port: False)
    yield


@pytest.fixture(autouse=True)
def _no_real_cifs_mount(monkeypatch):
    """Niemals echtes `sudo mount.cifs` aus einem Test heraus aufrufen.

    Die SMB-Mount-Tests benutzen einen bewusst toten Host (10.255.255.1), um den
    Fehlerpfad zu prüfen. Echtes mount.cifs gegen so einen Host schlägt aber NICHT
    schnell fehl — es blockiert minutenlang im CIFS-Netzwerk-Timeout als
    root-Kindprozess im uninterruptible D-State, den auch subprocess.timeout nicht
    killen kann. Das hängt die ganze Suite auf.

    Diese autouse-Fixture ersetzt den echten Mounter durch schnelle Fakes:
    - mount()/umount() gegen einen erreichbaren Mock-Host liefern Erfolg,
    - der tote Test-Host (10.255.255.x) liefert sofort einen sauberen Fehler.
    So bleibt die Reconcile-/Assign-/Delete-Logik testbar, ohne je das Netzwerk
    oder sudo anzufassen. Tests, die das echte Verhalten brauchen, können
    `mounter.mount`/`umount` lokal selbst überschreiben.
    """
    try:
        from hydrahive.smbmounts import mounter
    except Exception:
        yield
        return

    def _fake_mount(m):
        host = getattr(m, "host", "") or ""
        if host.startswith("10.255.255."):
            return False, "mount_failed"
        return True, mounter.mountpoint_for(m.project_id, m.name)

    def _fake_umount(m):
        return True, "unmounted"

    monkeypatch.setattr(mounter, "mount", _fake_mount, raising=True)
    monkeypatch.setattr(mounter, "umount", _fake_umount, raising=True)
    yield




@pytest.fixture
def vault_headers(client, auth_headers):
    """auth_headers + entsperrter Vault (docs/specs/vault.md). Für Tests der Vault-Seiten (z. B. Zugangsdaten)."""
    import time

    from hydrahive.api.middleware import users
    from hydrahive.vault import pins, tokens
    uid = users.verify("testuser", "testpass123")["user_id"]
    pins.set_pin(uid, "135790")
    tok = tokens.issue(uid, generation=pins.generation(uid), now=time.time())
    yield {**auth_headers, "X-HH-Vault": tok}
    pins.reset(uid)
