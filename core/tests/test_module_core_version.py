"""Mindestversion eines Moduls: Manifest-Validierung und Import-Grenze."""
from __future__ import annotations

import json
import sys

import pytest

from hydrahive._version import __version__
from hydrahive.modules import loader
from hydrahive.modules.manifest import ManifestError, ModuleManifest
from hydrahive.modules.registry import REGISTRY


def _write_manifest(folder, requirement):
    folder.mkdir(exist_ok=True)
    manifest = folder / "manifest.json"
    manifest.write_text(json.dumps({
        "id": folder.name, "name": folder.name, "version": "1.0.0", "min_core_version": requirement,
    }))
    return manifest


def test_too_new_core_requirement_skips_import_and_other_module_loads(mod_env, make_module, monkeypatch):
    base = mod_env / "modules"
    bad = make_module(base, "future")
    _write_manifest(bad, "99.0.0")
    good = make_module(base, "matching")
    _write_manifest(good, "2.0.0")
    monkeypatch.delitem(sys.modules, "hhmod_future", raising=False)

    loader.load_all()

    rejected = REGISTRY["future"]
    assert rejected.manifest.min_core_version == "99.0.0"
    assert not rejected.loaded
    assert "99.0.0" in rejected.error and f"installiert ist {__version__}." in rejected.error
    assert "benötigt" in rejected.error and "requires" in rejected.error
    assert "hhmod_future" not in sys.modules
    assert REGISTRY["matching"].loaded
    assert REGISTRY["matching"].ctx.routers


@pytest.mark.parametrize(
    ("minimum", "installed", "loads"),
    [("2.10.0", "2.9.0", False), ("2.9.0", "2.10.0", True)],
)
def test_loader_compares_core_version_segments_numerically(mod_env, make_module, monkeypatch, minimum, installed, loads):
    folder = make_module(mod_env / "modules", "numeric")
    _write_manifest(folder, minimum)
    monkeypatch.setattr(loader, "__version__", installed)

    result = loader._load_one(folder)

    assert result.loaded is loads
    if not loads:
        assert minimum in result.error and installed in result.error


@pytest.mark.parametrize("value", ["kaputt", "2.0", "2.0.0-rc1", "2.0.0\n", "٢.٠.٠", 2, None, [2, 0, 0]])
def test_invalid_min_core_version_raises_manifest_error(tmp_path, value):
    path = _write_manifest(tmp_path / "invalid", value)
    with pytest.raises(ManifestError, match=r"min_core_version.*X\.Y\.Z"):
        ModuleManifest.load(path)


def test_missing_min_core_version_keeps_legacy_default(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text('{"id":"legacy","name":"Legacy","version":"1.0.0"}')
    assert ModuleManifest.load(path).min_core_version == "2.0.0"


def test_admin_module_list_includes_core_version_error(client, admin_headers, tmp_path, monkeypatch):
    from hydrahive.api.routes import modules

    folder = tmp_path / "future-ui"
    _write_manifest(folder, "99.0.0")
    rejected = loader._load_one(folder)
    monkeypatch.setattr(modules, "REGISTRY", {rejected.name: rejected})
    monkeypatch.setattr(modules.hub_client, "refresh", lambda: None)
    monkeypatch.setattr(modules.hub_client, "read_hub_index", lambda: {"modules": []})
    monkeypatch.setattr(modules.installer, "available_version", lambda _: None)

    response = client.get("/api/admin/modules", headers=admin_headers)

    assert response.status_code == 200
    entry, = response.json()["modules"]
    assert entry["installed"] and not entry["loaded"]
    assert entry["error"] == rejected.error
    assert "99.0.0" in entry["error"] and f"installiert ist {__version__}." in entry["error"]
