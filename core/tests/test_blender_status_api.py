"""Blender (headless) als Zusatz-Modul: Status, Sperre und API.

Entscheidungen Till (30.11.2026): nur mit NVIDIA-Grafikkarte, ab 5 GB Grafikspeicher; Installation wird bei zu kleiner
oder fehlender Karte GESPERRT (wie Local Media), nicht nur gewarnt.
"""
from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from hydrahive.system import blender_status as bs

GIB = 1024**3


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    etc, bdir = tmp_path / "etc", tmp_path / "blender"
    etc.mkdir()
    monkeypatch.setattr(bs.settings, "config_dir", etc, raising=False)
    monkeypatch.setattr(bs.settings, "blender_dir", bdir, raising=False)
    monkeypatch.setattr(bs, "_free_bytes", lambda _p: 100 * GIB)
    monkeypatch.delenv("HH_BLENDER_MIN_VRAM_MIB", raising=False)
    return tmp_path


def _gpu(monkeypatch: pytest.MonkeyPatch, gpus: list[tuple[str, int]] | None) -> None:
    monkeypatch.setattr(bs, "_query_gpus", lambda: gpus)


def _install(env: Path) -> None:
    exe = env / "blender" / "current" / "blender"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    (env / "etc" / "blender.enabled").write_text("1")


def test_no_gpu_blocks(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _gpu(monkeypatch, None)
    st = bs.get_status()
    assert st["can_install"] is False and st["blocked_reason"] == "no_gpu"


def test_default_minimum_is_5_gb(env: Path) -> None:
    assert bs.min_vram_mib() == 5000


def test_4_gb_card_is_blocked_and_5_gb_card_is_allowed(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _gpu(monkeypatch, [("GTX 1650", 4096)])
    st = bs.get_status()
    assert st["can_install"] is False and st["blocked_reason"] == "vram_too_small"
    _gpu(monkeypatch, [("Quadro P2200", 5120)])
    st = bs.get_status()
    assert st["can_install"] is True and st["blocked_reason"] is None


def test_best_card_counts(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _gpu(monkeypatch, [("klein", 2048), ("RTX 5060 Ti", 16311)])
    st = bs.get_status()
    assert st["can_install"] is True and st["gpu"]["name"] == "RTX 5060 Ti"


def test_too_little_disk_blocks(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _gpu(monkeypatch, [("RTX 5060 Ti", 16311)])
    monkeypatch.setattr(bs, "_free_bytes", lambda _p: 2 * GIB)
    assert bs.get_status()["blocked_reason"] == "disk_too_small"


def test_minimum_can_be_overridden_by_env(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _gpu(monkeypatch, [("GTX 1650", 4096)])
    monkeypatch.setenv("HH_BLENDER_MIN_VRAM_MIB", "4000")
    assert bs.get_status()["can_install"] is True
    monkeypatch.setenv("HH_BLENDER_MIN_VRAM_MIB", "kaputt")
    assert bs.min_vram_mib() == 5000


def test_marker_without_program_is_not_installed(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Abgebrochene Installation: Marker allein darf nicht „installiert“ heißen.
    _gpu(monkeypatch, [("RTX 5060 Ti", 16311)])
    (env / "etc" / "blender.enabled").write_text("1")
    st = bs.get_status()
    assert st["installed"] is False
    assert st["can_uninstall"] is True       # aufräumen bleibt möglich


def test_installed_when_marker_and_program(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _gpu(monkeypatch, [("RTX 5060 Ti", 16311)])
    _install(env)
    st = bs.get_status()
    assert st["installed"] is True and st["can_install"] is False and st["can_uninstall"] is True
    assert os.access(bs.blender_exe(), os.X_OK)


# ------------------------------------------------------------------ API

@pytest.fixture
def route():
    from hydrahive.api.routes import system_blender, system_local_media
    return system_blender, system_local_media


@pytest.fixture
def trigger(tmp_path: Path, route, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / ".local_media_request"
    monkeypatch.setattr(route[1], "_trigger", lambda: path)
    monkeypatch.setattr(route[1], "_log_path", lambda: tmp_path / "x.log")
    return path


@pytest.fixture
def set_status(route, monkeypatch: pytest.MonkeyPatch):
    base = {"installed": False, "can_install": True, "can_uninstall": False, "blocked_reason": None,
            "gpu": {"name": "RTX 5060 Ti", "vram_mib": 16311}, "min_vram_mib": 5000, "free_bytes": 100 * GIB,
            "min_free_bytes": 6 * GIB, "download_bytes": 380 * 1024**2, "installed_bytes": 1100 * 1024**2}

    def _set(**changes: object) -> None:
        monkeypatch.setattr(route[0], "get_status", lambda: {**base, **changes})
    return _set


def test_requires_auth_and_admin(client, auth_headers, trigger: Path) -> None:
    assert client.post("/api/system/blender/install").status_code == 401
    assert client.get("/api/system/blender/status", headers=auth_headers).status_code == 403
    assert client.post("/api/system/blender/install", headers=auth_headers).status_code == 403
    assert not trigger.exists()


def test_install_writes_fixed_word(client, admin_headers, set_status, trigger: Path) -> None:
    set_status()
    assert client.post("/api/system/blender/install", headers=admin_headers).status_code == 200
    assert trigger.read_text() == "blender-install"


def test_install_blocked_returns_409_and_writes_nothing(client, admin_headers, set_status, trigger: Path) -> None:
    set_status(can_install=False, blocked_reason="vram_too_small")
    r = client.post("/api/system/blender/install", headers=admin_headers)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "blender_blocked"
    assert r.json()["detail"]["params"]["reason"] == "vram_too_small"
    assert not trigger.exists()


def test_uninstall_needs_installation(client, admin_headers, set_status, trigger: Path) -> None:
    set_status()
    r = client.post("/api/system/blender/uninstall", headers=admin_headers)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "blender_not_installed"
    set_status(installed=True, can_install=False, can_uninstall=True)
    assert client.post("/api/system/blender/uninstall", headers=admin_headers).status_code == 200
    assert trigger.read_text() == "blender-uninstall"


def test_shares_the_request_file_with_local_media(client, admin_headers, set_status, trigger: Path) -> None:
    """Blender und ComfyUI-Installation dürfen nie gleichzeitig laufen: eine gemeinsame Anfrage-Datei."""
    set_status()
    trigger.write_text("install")                       # Local-Media-Installation läuft
    r = client.post("/api/system/blender/install", headers=admin_headers)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "local_media_busy"
    assert trigger.read_text() == "install"


def test_status_reports_pending_request(client, admin_headers, set_status, trigger: Path) -> None:
    set_status()
    trigger.write_text("blender-install")
    body = client.get("/api/system/blender/status", headers=admin_headers).json()
    assert body["running"] is True and body["running_action"] == "blender-install"
