"""Tests für hydrahive.modules.loader (load_all)."""
from __future__ import annotations

import json
import logging
import types


def test_load_all_loads_module_and_migrations(mod_env, make_module):
    from hydrahive.db.connection import db
    make_module(mod_env / "modules", "alpha")   # == settings.modules_dir
    from hydrahive.modules.loader import load_all
    from hydrahive.modules.registry import REGISTRY
    load_all()
    assert REGISTRY["alpha"].loaded is True
    assert REGISTRY["alpha"].ctx.routers
    with db() as c:
        count = c.execute(
            "SELECT COUNT(*) FROM module_schema_version WHERE module_id='alpha'"
        ).fetchone()[0]
    assert count == 1


def test_load_all_isolates_broken_module(mod_env, make_module):
    make_module(mod_env / "modules", "good")
    bad = mod_env / "modules" / "bad"
    (bad / "backend").mkdir(parents=True)
    (bad / "manifest.json").write_text('{"id":"bad","name":"B","version":"1"}')
    (bad / "backend" / "__init__.py").write_text("raise RuntimeError('boom')\n")
    from hydrahive.modules.loader import load_all
    from hydrahive.modules.registry import REGISTRY
    load_all()
    assert REGISTRY["good"].loaded is True
    assert REGISTRY["bad"].loaded is False and REGISTRY["bad"].error


def test_load_all_module_without_register(mod_env):
    md = mod_env / "modules" / "noreg"; (md / "backend").mkdir(parents=True)
    (md / "manifest.json").write_text('{"id":"noreg","name":"N","version":"1.0.0"}')
    (md / "backend" / "__init__.py").write_text("x = 1\n")  # kein register
    from hydrahive.modules.loader import load_all
    from hydrahive.modules.registry import REGISTRY
    load_all()
    assert REGISTRY["noreg"].loaded is False
    assert "register" in (REGISTRY["noreg"].error or "")


def test_load_all_idempotent_rerun(mod_env, make_module):
    from hydrahive.db.connection import db
    make_module(mod_env / "modules", "beta")
    from hydrahive.modules.loader import load_all
    from hydrahive.modules.registry import REGISTRY
    load_all(); load_all()
    assert "beta" in REGISTRY and REGISTRY["beta"].loaded is True
    with db() as c:
        assert c.execute("SELECT COUNT(*) FROM module_schema_version WHERE module_id='beta'").fetchone()[0] == 1


def _hub_tasks(mod_env, make_module, version="1.6.0"):
    """Fake-Hub-Cache mit tasks <version> (mod_env setzt module_hub_cache auf tmp/hub)."""
    md = make_module(mod_env / "hub", "tasks")
    (md / "manifest.json").write_text(json.dumps({"id": "tasks", "name": "Aufgaben", "version": version}))
    return md


def _forbid_git(monkeypatch):
    """Belegt „kein Netz/kein git“: jeder Git-Aufruf des Hub-Clients schlägt den Test fehl."""
    from hydrahive.modules import hub_client

    calls: list[list[str]] = []

    def no_git(args, cwd=None):
        calls.append(args)
        raise AssertionError(f"git darf nicht aufgerufen werden: {args}")

    monkeypatch.setattr(hub_client, "_run_git", no_git)
    return calls


def test_ensure_required_bundled_modules_installs_missing_task_from_hub_cache(mod_env, make_module, monkeypatch, caplog):
    """D2: fehlendes tasks wird aus dem Hub-Cache mit der aktuellen Version eingespielt, Log nennt die Version."""
    from hydrahive.modules.loader import ensure_required_bundled_modules

    _hub_tasks(mod_env, make_module, "1.6.0")
    calls = _forbid_git(monkeypatch)
    with caplog.at_level(logging.INFO, logger="hydrahive.modules.loader"):
        ensure_required_bundled_modules()

    dst = mod_env / "modules" / "tasks"
    assert json.loads((dst / "manifest.json").read_text())["version"] == "1.6.0"
    assert (dst / "backend" / "__init__.py").is_file()
    assert "Version 1.6.0" in caplog.text
    assert calls == []


def test_ensure_required_bundled_modules_repairs_manifestless_task_dir_offline(mod_env, make_module, monkeypatch, caplog):
    """D2+D3: manifestloses tasks wird ohne Netz (kein git-Aufruf) aus dem gefüllten Cache repariert."""
    from hydrahive.modules.loader import ensure_required_bundled_modules

    _hub_tasks(mod_env, make_module, "1.6.0")
    broken = mod_env / "modules" / "tasks"
    broken.mkdir(parents=True)
    (broken / "stale.txt").write_text("broken")
    calls = _forbid_git(monkeypatch)

    with caplog.at_level(logging.INFO, logger="hydrahive.modules.loader"):
        ensure_required_bundled_modules()

    assert not (broken / "stale.txt").exists()
    assert json.loads((broken / "manifest.json").read_text())["version"] == "1.6.0"
    assert "Version 1.6.0" in caplog.text
    assert calls == []


def test_ensure_required_bundled_modules_repairs_empty_task_dir(mod_env, make_module, monkeypatch):
    """D2: leeres tasks-Verzeichnis (Befund /var/lib/hydrahive2/modules/tasks) wird repariert."""
    from hydrahive.modules.loader import ensure_required_bundled_modules

    _hub_tasks(mod_env, make_module, "1.6.0")
    (mod_env / "modules" / "tasks").mkdir(parents=True)
    _forbid_git(monkeypatch)

    ensure_required_bundled_modules()

    assert json.loads((mod_env / "modules" / "tasks" / "manifest.json").read_text())["version"] == "1.6.0"


def test_ensure_required_bundled_modules_no_repo_copy_anymore(mod_env, make_module, monkeypatch):
    """Eine (alte) Kopie im Kern-Repo wird NICHT mehr genutzt, nur der Hub-Cache zählt."""
    from hydrahive.modules import hub_client
    from hydrahive.modules.loader import ensure_required_bundled_modules

    old = make_module(mod_env / "repo" / "modules", "tasks")
    (old / "manifest.json").write_text(json.dumps({"id": "tasks", "name": "Aufgaben", "version": "1.0.0"}))
    _hub_tasks(mod_env, make_module, "1.6.0")
    monkeypatch.setattr(hub_client, "_run_git", lambda *a, **k: (_ for _ in ()).throw(AssertionError("kein git")))

    ensure_required_bundled_modules()

    assert json.loads((mod_env / "modules" / "tasks" / "manifest.json").read_text())["version"] == "1.6.0"


def test_ensure_required_bundled_modules_fetches_hub_once_when_cache_empty(mod_env, make_module, monkeypatch, caplog):
    """Leerer Cache: genau ein Abruf (clone) mit kurzem Timeout, danach Reparatur aus dem frischen Cache."""
    from hydrahive.modules import hub_client
    from hydrahive.modules.loader import ensure_required_bundled_modules

    seen: list[tuple[list[str], int]] = []

    def fake_git(args, cwd=None):
        seen.append((args, hub_client._GIT_TIMEOUT))
        assert args[0] == "clone"
        _hub_tasks(mod_env, make_module, "1.6.0")   # „Netz“ liefert den Hub
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(hub_client, "_run_git", fake_git)
    with caplog.at_level(logging.INFO, logger="hydrahive.modules.loader"):
        ensure_required_bundled_modules()

    assert len(seen) == 1 and seen[0][1] <= 20
    assert hub_client._GIT_TIMEOUT == 15           # Timeout wieder zurückgesetzt
    assert json.loads((mod_env / "modules" / "tasks" / "manifest.json").read_text())["version"] == "1.6.0"
    assert "Version 1.6.0" in caplog.text


def test_ensure_required_bundled_modules_without_cache_and_network_warns_only(mod_env, monkeypatch, caplog):
    """D3-Grenzfall: kein Cache, kein Netz → Warnung, keine Exception, Loader startet weiter."""
    from hydrahive.modules import hub_client
    from hydrahive.modules.loader import ensure_required_bundled_modules, load_all

    def offline(args, cwd=None):
        return types.SimpleNamespace(returncode=128, stdout="", stderr="Could not resolve host: github.com")

    monkeypatch.setattr(hub_client, "_run_git", offline)
    with caplog.at_level(logging.WARNING, logger="hydrahive.modules.loader"):
        ensure_required_bundled_modules()      # darf nicht werfen
        load_all()                             # Dienststart läuft weiter

    assert not (mod_env / "modules" / "tasks" / "manifest.json").exists()
    assert "Modul-Hub nicht erreichbar" in caplog.text
    assert "nicht repariert" in caplog.text


def test_ensure_required_bundled_modules_does_not_overwrite_installed_task(mod_env, make_module, monkeypatch):
    """Intaktes tasks bleibt unverändert, ohne git-Aufruf."""
    from hydrahive.modules.loader import ensure_required_bundled_modules

    _hub_tasks(mod_env, make_module, "1.6.0")
    installed = make_module(mod_env / "modules", "tasks")
    marker = installed / "custom.txt"
    marker.write_text("keep")
    before = (installed / "manifest.json").read_text()
    calls = _forbid_git(monkeypatch)

    ensure_required_bundled_modules()

    assert marker.read_text() == "keep"
    assert (installed / "manifest.json").read_text() == before
    assert calls == []
