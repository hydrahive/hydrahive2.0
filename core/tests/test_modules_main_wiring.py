"""Task 6 — mount_module_routers: Routers aus dem REGISTRY in eine FastAPI-App einbauen."""
from __future__ import annotations


def test_mount_module_routers(mod_env, make_module):
    make_module(mod_env / "modules", "alpha")
    from fastapi import FastAPI
    from hydrahive.modules.loader import load_all
    from hydrahive.api.main import mount_module_routers
    load_all()
    test_app = FastAPI()
    mount_module_routers(test_app)
    paths = {r.path for r in test_app.routes if hasattr(r, "path")}
    assert "/api/modules/alpha/ping" in paths


def test_core_version_in_api_metadata_and_health(monkeypatch):
    from hydrahive._version import __version__
    from hydrahive.api import main

    monkeypatch.setattr(main, "current_status", lambda: ("abc123", 0))
    assert __version__ == _pyproject_version()
    assert main.app.openapi()["info"]["version"] == __version__
    assert main.health()["version"] == __version__


def _pyproject_version() -> str:
    import tomllib
    from pathlib import Path
    return tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text())["project"]["version"]


def test_core_version_has_single_source_in_pyproject():
    """Keine zweite Zahl im Code: ``_version.py`` und der Helpdesk-Bericht lesen die Version, sie definieren keine."""
    import re
    from pathlib import Path
    src = Path(__file__).resolve().parents[1] / "src" / "hydrahive"
    for rel in ("_version.py", "helpdesk/_report.py"):
        text = (src / rel).read_text()
        assert not re.search(r"\b[0-9]+\.[0-9]+\.[0-9]+\b", text), f"{rel} enthält eine feste Versionszahl"
