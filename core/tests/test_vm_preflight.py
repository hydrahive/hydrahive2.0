"""VM-Preflight: prueft nur lesend, ob dieser Host VMs (inkl. UEFI) starten kann.

Der Home-Assistant-Assistent (und jeder andere VM-Nutzer) fragt das VOR dem
Download ab, damit der Nutzer klare Hinweise statt spaeter QEMU-Fehler bekommt.
"""
from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Alles vorhanden: KVM, qemu, OVMF, Bridge, viel Platz/RAM."""
    from hydrahive.vms import preflight as pf
    monkeypatch.setattr(pf, "_kvm_present", lambda: True)
    monkeypatch.setattr(pf, "_which", lambda n: f"/usr/bin/{n}")
    monkeypatch.setattr(pf, "_bridge_exists", lambda b: True)
    monkeypatch.setattr(pf, "_free_disk_gb", lambda p: 500.0)
    monkeypatch.setattr(pf, "_mem_available_mb", lambda: 40000)
    monkeypatch.setattr("hydrahive.vms.firmware.find_ovmf",
                        lambda: (tmp_path / "c.fd", tmp_path / "v.fd"))
    return pf


def _by_id(result: dict) -> dict:
    return {c["id"]: c for c in result["checks"]}


def test_all_ok(env):
    r = env.run_preflight(need_disk_gb=32, need_ram_mb=4096, need_uefi=True)
    assert r["ok"] is True
    assert all(c["ok"] for c in r["checks"])
    assert {"kvm", "qemu", "qemu_img", "ovmf", "bridge", "disk", "ram"} <= set(_by_id(r))


def test_missing_kvm_blocks(env, monkeypatch):
    monkeypatch.setattr(env, "_kvm_present", lambda: False)
    r = env.run_preflight(need_disk_gb=32, need_ram_mb=4096, need_uefi=True)
    assert r["ok"] is False
    assert _by_id(r)["kvm"]["ok"] is False
    assert _by_id(r)["kvm"]["hint"]


def test_missing_ovmf_only_matters_for_uefi(env, monkeypatch):
    monkeypatch.setattr("hydrahive.vms.firmware.find_ovmf", lambda: None)
    assert env.run_preflight(need_uefi=True)["ok"] is False
    r = env.run_preflight(need_uefi=False)
    assert r["ok"] is True
    assert _by_id(r)["ovmf"]["required"] is False


def test_too_little_disk(env, monkeypatch):
    monkeypatch.setattr(env, "_free_disk_gb", lambda p: 10.0)
    r = env.run_preflight(need_disk_gb=32)
    assert r["ok"] is False
    assert _by_id(r)["disk"]["ok"] is False
    assert "32" in _by_id(r)["disk"]["detail"]


def test_too_little_ram(env, monkeypatch):
    monkeypatch.setattr(env, "_mem_available_mb", lambda: 1000)
    r = env.run_preflight(need_ram_mb=4096)
    assert r["ok"] is False
    assert _by_id(r)["ram"]["ok"] is False


def test_missing_bridge_blocks_only_bridged(env, monkeypatch):
    monkeypatch.setattr(env, "_bridge_exists", lambda b: False)
    assert env.run_preflight(network_mode="bridged")["ok"] is False
    assert env.run_preflight(network_mode="isolated")["ok"] is True


def test_tcg_fallback_is_warning_not_block(env, monkeypatch):
    """Ohne KVM laeuft QEMU per Emulation (langsam) — fuer HAOS nicht sinnvoll,
    daher blockiert 'require_kvm'; ohne diese Anforderung nur Warnung."""
    monkeypatch.setattr(env, "_kvm_present", lambda: False)
    r = env.run_preflight(require_kvm=False)
    assert r["ok"] is True
    assert _by_id(r)["kvm"]["ok"] is False
    assert _by_id(r)["kvm"]["required"] is False


def test_route_requires_auth(client):
    assert client.get("/api/vms/preflight").status_code in (401, 403)


def test_route_returns_checks(client, admin_headers, env):
    r = client.get("/api/vms/preflight?need_uefi=true&need_disk_gb=32&need_ram_mb=4096",
                   headers=admin_headers)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] is True and j["checks"]


def test_route_not_shadowed_by_vm_id(client, admin_headers, env):
    r = client.get("/api/vms/preflight", headers=admin_headers)
    assert r.status_code == 200
    assert "checks" in r.json()
