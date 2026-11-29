"""Erststart ohne Update-Hinweis (Review 29.11.2026, Welle 1, F1).

Auf einer frischen Installation ist ``access_seen_capabilities`` leer. Früher galt
dann jede admin_only-Funktion als „neu nach dem Update“, und das Cockpit zeigte
das Banner „Neue Freigaben nach dem Update“. Jetzt bestätigt der Erststart die
admin_only-Funktionen gleich. Ein späteres Update mit neuer admin_only-Funktion
meldet genau diese weiter. Eine bestehende Installation wird nicht verändert.

Jeder Test bekommt eine eigene, frische Datenbank im tmp_path, damit die
Vorbedingung „Tabelle leer“ unabhängig von anderen Tests gilt.
"""
from __future__ import annotations

import json

import pytest

from hydrahive.access import bootstrap, capabilities
from hydrahive.db.connection import db
from hydrahive.modules.manifest import ModuleManifest


@pytest.fixture
def fresh(setup_test_env, tmp_path, monkeypatch):
    from hydrahive.db import init_db
    from hydrahive.settings import settings
    monkeypatch.setattr(settings, "sessions_db", tmp_path / "fresh.db", raising=False)
    init_db()
    cat = capabilities.Catalog.with_core()
    monkeypatch.setattr(capabilities, "CATALOG", cat)
    return cat


def _module(cat, tmp_path, mid, caps):
    p = tmp_path / f"{mid}.json"
    p.write_text(json.dumps({"id": mid, "name": mid, "version": "1.0.0", "capabilities": caps}))
    cat.register_module(ModuleManifest.load(p))


def _seen() -> dict[str, int]:
    with db() as c:
        return {r[0]: r[1] for r in c.execute("SELECT capability, acknowledged FROM access_seen_capabilities")}


def test_first_run_has_no_pending_notice(fresh, tmp_path):
    _module(fresh, tmp_path, "fra", [{"id": "fra.control", "label": "a", "default": "admin_only"}])
    assert _seen() == {}
    new = bootstrap.apply_defaults()
    assert "core.vms" in new and "fra.control" in new
    assert bootstrap.pending_notice() == []


def test_update_with_new_admin_only_capability_is_pending(fresh, tmp_path):
    bootstrap.apply_defaults()
    _module(fresh, tmp_path, "frb", [
        {"id": "frb.control", "label": "b", "default": "admin_only"},
        {"id": "module.frb", "label": "b", "default": "everyone"},
    ])
    bootstrap.apply_defaults()
    assert bootstrap.pending_notice() == ["frb.control"]


def test_existing_install_is_not_changed(fresh, tmp_path):
    with db() as c:
        c.execute(
            "INSERT INTO access_seen_capabilities (capability, default_kind, first_seen, acknowledged) "
            "VALUES ('core.vms', 'admin_only', '2026-01-01T00:00:00Z', 0)"
        )
    bootstrap.apply_defaults()
    seen = _seen()
    assert seen["core.vms"] == 0
    assert all(ack == 0 for ack in seen.values())
    assert "core.vms" in bootstrap.pending_notice()
    assert "core.containers" in bootstrap.pending_notice()
