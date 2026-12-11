"""Per-VM firmware (bios|uefi) — Migration, qemu_args, API, NVRAM-Lebenszyklus.

Hintergrund: Home Assistant OS (und viele Cloud-/OVA-Images) booten nur per UEFI.
Ohne Firmware-Auswahl konnte das VM-System sie nicht starten. UEFI = OVMF als
pflash (Code readonly + pro VM eigene Kopie der Variablen/NVRAM).
"""
from __future__ import annotations

from pathlib import Path

import pytest


def _make_vm(firmware: str = "bios", vm_id: str = "vm-test"):
    from hydrahive.vms.models import VM
    return VM(
        vm_id=vm_id, owner="admin", name="t", cpu=2, ram_mb=2048, disk_gb=20,
        qcow2_path="/tmp/test.qcow2", network_mode="bridged",
        desired_state="stopped", actual_state="created",
        created_at="2026-01-01T00:00:00Z", updated_at="2026-01-01T00:00:00Z",
        firmware=firmware,
    )


@pytest.fixture
def fake_ovmf(tmp_path, monkeypatch):
    code = tmp_path / "OVMF_CODE.fd"
    vars_ = tmp_path / "OVMF_VARS.fd"
    code.write_bytes(b"code")
    vars_.write_bytes(b"vars-template")
    monkeypatch.setattr("hydrahive.vms.firmware.find_ovmf", lambda: (code, vars_))
    return code, vars_


# --- find_ovmf ---------------------------------------------------------------

def test_find_ovmf_returns_first_existing_pair(tmp_path, monkeypatch):
    from hydrahive.vms import firmware
    code = tmp_path / "C.fd"
    vars_ = tmp_path / "V.fd"
    code.write_bytes(b"c")
    vars_.write_bytes(b"v")
    monkeypatch.setattr(firmware, "_CANDIDATES", [
        (tmp_path / "nope-C.fd", tmp_path / "nope-V.fd"),
        (code, vars_),
    ])
    monkeypatch.delenv("HH_VMS_OVMF_CODE", raising=False)
    monkeypatch.delenv("HH_VMS_OVMF_VARS", raising=False)
    assert firmware.find_ovmf() == (code, vars_)


def test_find_ovmf_needs_both_files(tmp_path, monkeypatch):
    from hydrahive.vms import firmware
    code = tmp_path / "C.fd"
    code.write_bytes(b"c")  # VARS fehlt
    monkeypatch.setattr(firmware, "_CANDIDATES", [(code, tmp_path / "missing.fd")])
    monkeypatch.delenv("HH_VMS_OVMF_CODE", raising=False)
    monkeypatch.delenv("HH_VMS_OVMF_VARS", raising=False)
    assert firmware.find_ovmf() is None


def test_find_ovmf_env_override(tmp_path, monkeypatch):
    from hydrahive.vms import firmware
    code = tmp_path / "mycode.fd"
    vars_ = tmp_path / "myvars.fd"
    code.write_bytes(b"c")
    vars_.write_bytes(b"v")
    monkeypatch.setattr(firmware, "_CANDIDATES", [])
    monkeypatch.setenv("HH_VMS_OVMF_CODE", str(code))
    monkeypatch.setenv("HH_VMS_OVMF_VARS", str(vars_))
    assert firmware.find_ovmf() == (code, vars_)


# --- qemu_args ---------------------------------------------------------------

def test_bios_vm_has_no_pflash(fake_ovmf):
    from hydrahive.vms.qemu_args import build_qemu_args
    args = build_qemu_args(_make_vm("bios"), vnc_port=5950)
    assert not any("pflash" in a for a in args)


def test_uefi_vm_gets_two_pflash_drives(fake_ovmf, tmp_path, monkeypatch):
    from hydrahive.vms import firmware
    from hydrahive.vms.qemu_args import build_qemu_args
    monkeypatch.setattr(firmware, "nvram_path", lambda vm_id: tmp_path / f"{vm_id}.fd")
    code, _ = fake_ovmf
    args = build_qemu_args(_make_vm("uefi"), vnc_port=5950)
    pflash = [a for a in args if a.startswith("if=pflash")]
    assert len(pflash) == 2
    assert any(f"file={code}" in a and "readonly=on" in a for a in pflash)
    # Variablen: pro VM eigene schreibbare Datei, NICHT die Vorlage
    vars_arg = next(a for a in pflash if "readonly=on" not in a)
    assert "vm-test" in vars_arg


def test_uefi_without_ovmf_raises(monkeypatch):
    from hydrahive.vms import firmware
    from hydrahive.vms.qemu_args import build_qemu_args
    monkeypatch.setattr("hydrahive.vms.firmware.find_ovmf", lambda: None)
    with pytest.raises(firmware.FirmwareError) as ei:
        build_qemu_args(_make_vm("uefi"), vnc_port=5950)
    assert ei.value.code == "ovmf_missing"


# --- NVRAM -------------------------------------------------------------------

def test_ensure_nvram_copies_template_once(fake_ovmf, tmp_path, monkeypatch):
    from hydrahive.vms import firmware
    monkeypatch.setattr(firmware, "nvram_path", lambda vm_id: tmp_path / f"{vm_id}.fd")
    p = firmware.ensure_nvram(_make_vm("uefi"))
    assert p.read_bytes() == b"vars-template"
    p.write_bytes(b"geaendert-vom-gast")  # Gast hat Boot-Eintraege geschrieben
    firmware.ensure_nvram(_make_vm("uefi"))
    assert p.read_bytes() == b"geaendert-vom-gast"  # nicht ueberschrieben


def test_ensure_nvram_noop_for_bios(fake_ovmf, tmp_path, monkeypatch):
    from hydrahive.vms import firmware
    monkeypatch.setattr(firmware, "nvram_path", lambda vm_id: tmp_path / f"{vm_id}.fd")
    assert firmware.ensure_nvram(_make_vm("bios")) is None
    assert not (tmp_path / "vm-test.fd").exists()


def test_remove_nvram(tmp_path, monkeypatch):
    from hydrahive.vms import firmware
    monkeypatch.setattr(firmware, "nvram_path", lambda vm_id: tmp_path / f"{vm_id}.fd")
    (tmp_path / "vm-x.fd").write_bytes(b"x")
    firmware.remove_nvram("vm-x")
    assert not (tmp_path / "vm-x.fd").exists()
    firmware.remove_nvram("vm-x")  # idempotent


# --- Migration + DB ----------------------------------------------------------

def test_migration_adds_firmware_column_default_bios(client):
    from hydrahive.db.connection import db
    with db() as conn:
        cols = {row[1]: row for row in conn.execute("PRAGMA table_info(vms)").fetchall()}
    assert "firmware" in cols
    assert cols["firmware"][3] == 1  # NOT NULL
    assert cols["firmware"][4] == "'bios'"


def test_existing_vm_defaults_to_bios(client):
    from hydrahive.vms import db as vmdb
    vm = vmdb.create_vm(owner="admin", name="fwdefault", cpu=1, ram_mb=512,
                        disk_gb=5, qcow2_path="/tmp/x.qcow2")
    assert vm.firmware == "bios"


# --- API ---------------------------------------------------------------------

@pytest.fixture
def stub_disk_create(monkeypatch):
    async def _fake_create(vm_id: str, size_gb: int) -> Path:
        return Path(f"/tmp/{vm_id}.qcow2")
    monkeypatch.setattr("hydrahive.api.routes.vms_lifecycle.vmdisk.create_qcow2", _fake_create)


def _body(name: str, **extra) -> dict:
    return {"name": name, "cpu": 1, "ram_mb": 512, "disk_gb": 5,
            "network_mode": "bridged", **extra}


def test_create_vm_uefi_persists(client, admin_headers, stub_disk_create):
    r = client.post("/api/vms", headers=admin_headers, json=_body("uefivm", firmware="uefi"))
    assert r.status_code == 201, r.text
    assert r.json()["firmware"] == "uefi"


def test_create_vm_default_firmware_bios(client, admin_headers, stub_disk_create):
    r = client.post("/api/vms", headers=admin_headers, json=_body("biosvm"))
    assert r.status_code == 201, r.text
    assert r.json()["firmware"] == "bios"


def test_create_vm_invalid_firmware_400(client, admin_headers, stub_disk_create):
    r = client.post("/api/vms", headers=admin_headers, json=_body("badfw", firmware="coreboot"))
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "vm_firmware_invalid"


def test_patch_vm_firmware(client, admin_headers, stub_disk_create):
    vm_id = client.post("/api/vms", headers=admin_headers, json=_body("fwswitch")).json()["vm_id"]
    r = client.patch(f"/api/vms/{vm_id}", headers=admin_headers, json={"firmware": "uefi"})
    assert r.status_code == 200, r.text
    assert r.json()["firmware"] == "uefi"


def test_patch_vm_invalid_firmware_400(client, admin_headers, stub_disk_create):
    vm_id = client.post("/api/vms", headers=admin_headers, json=_body("fwbad2")).json()["vm_id"]
    r = client.patch(f"/api/vms/{vm_id}", headers=admin_headers, json={"firmware": "x"})
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "vm_firmware_invalid"


def test_delete_vm_removes_nvram(client, admin_headers, stub_disk_create, tmp_path, monkeypatch):
    from hydrahive.vms import firmware
    monkeypatch.setattr(firmware, "nvram_path", lambda vm_id: tmp_path / f"{vm_id}.fd")
    vm_id = client.post("/api/vms", headers=admin_headers,
                        json=_body("fwdel", firmware="uefi")).json()["vm_id"]
    nv = tmp_path / f"{vm_id}.fd"
    nv.write_bytes(b"nv")
    r = client.delete(f"/api/vms/{vm_id}", headers=admin_headers)
    assert r.status_code == 204, r.text
    assert not nv.exists()
