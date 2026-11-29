"""Review Welle 3, R3: verwaiste Routen und Funktionen sind entfernt und kommen nicht unbemerkt zurück.

Vor dem Löschen gegen Kern, hydrahive2-modules@main und hydralink-work gegrept (Beleg im PR #842):
keine Aufrufer außer den eigenen Tests.
- ``GET /api/llm/effort-models``: Frontend nutzt nur ``/api/llm/effort-levels``.
- ``POST /api/system/install-voice`` + ``GET /api/system/install-voice/log``: Ersatz ``/api/system/addons/*``.
- ``db.session_metrics.daily_rollup``, ``archive.safe_rm.mounts_below``, ``federation.registry.refresh_all_cards``.
"""
from __future__ import annotations

import importlib

import pytest


def _routes() -> set[tuple[str, str]]:
    from hydrahive.api import main
    out: set[tuple[str, str]] = set()
    for r in main.app.routes:
        for m in getattr(r, "methods", None) or ():
            out.add((m, getattr(r, "path", "")))
    return out


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/llm/effort-models"),
    ("POST", "/api/system/install-voice"),
    ("GET", "/api/system/install-voice/log"),
])
def test_route_ist_nicht_mehr_registriert(method, path):
    assert (method, path) not in _routes()


def test_ersatzrouten_bleiben():
    routes = _routes()
    assert ("GET", "/api/llm/effort-levels") in routes
    assert ("POST", "/api/system/addons/{addon}/install") in routes
    assert ("GET", "/api/system/addons/log") in routes


def test_effort_models_liefert_404(client, auth_headers):
    assert client.get("/api/llm/effort-models", headers=auth_headers).status_code == 404


@pytest.mark.parametrize("method,path", [
    ("post", "/api/system/install-voice"),
    ("get", "/api/system/install-voice/log"),
])
def test_install_voice_liefert_404_auch_fuer_admin(client, admin_headers, method, path):
    assert getattr(client, method)(path, headers=admin_headers).status_code in (404, 405)


@pytest.mark.parametrize("module,name", [
    ("hydrahive.db.session_metrics", "daily_rollup"),
    ("hydrahive.archive.safe_rm", "mounts_below"),
    ("hydrahive.federation.registry", "refresh_all_cards"),
    ("hydrahive.api.routes.system_admin", "VOICE_LOG"),
    ("hydrahive.api.routes.system_admin", "trigger_voice_install"),
    ("hydrahive.api.routes.llm", "effort_models"),
])
def test_funktion_entfernt(module, name):
    assert not hasattr(importlib.import_module(module), name)


def test_voice_log_pfad_entfernt_nachbarn_bleiben():
    from hydrahive.settings import settings
    assert not hasattr(type(settings), "voice_log")
    assert settings.update_log.name == "hydrahive2-update.log"


def test_verbleibende_nachbarn_funktionieren_noch():
    """Was neben den gelöschten Funktionen steht, bleibt importierbar (keine Kollateralschäden)."""
    from hydrahive.archive.safe_rm import remove_tree
    from hydrahive.db.session_metrics import totals_for_agent
    from hydrahive.federation.registry import fetch_card, remote_chat
    from hydrahive.llm._anthropic import EFFORT_PARAM_MODELS
    assert callable(remove_tree) and callable(totals_for_agent)
    assert callable(fetch_card) and callable(remote_chat)
    assert EFFORT_PARAM_MODELS        # wird weiter von _anthropic und dem Katalog genutzt
