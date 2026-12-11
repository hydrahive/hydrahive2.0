"""Preflight: kann dieser Host VMs starten? Nur lesend, keine Seiteneffekte.

Liefert je Pruefung {id, ok, required, detail, hint} — die UI zeigt `hint`
in Klartext, statt dass der Nutzer spaeter einen QEMU-Fehler entziffern muss.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from hydrahive.settings import settings
from hydrahive.vms import firmware as vmfw


def _kvm_present() -> bool:
    return Path("/dev/kvm").exists() and os.access("/dev/kvm", os.R_OK | os.W_OK)


def _which(name: str) -> str | None:
    return shutil.which(name)


def _bridge_exists(bridge: str) -> bool:
    return Path("/sys/class/net", bridge, "bridge").exists()


def _free_disk_gb(path: Path) -> float:
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return shutil.disk_usage(probe).free / (1024 ** 3)


def _mem_available_mb() -> int:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return 0


def _check(cid: str, ok: bool, detail: str, hint: str = "", required: bool = True) -> dict:
    return {"id": cid, "ok": ok, "required": required, "detail": detail,
            "hint": "" if ok else hint}


def run_preflight(*, need_disk_gb: int = 0, need_ram_mb: int = 0, need_uefi: bool = False,
                  network_mode: str = "bridged", require_kvm: bool = True) -> dict:
    checks: list[dict] = []

    kvm = _kvm_present()
    checks.append(_check(
        "kvm", kvm, "/dev/kvm verfuegbar" if kvm else "/dev/kvm fehlt oder nicht zugreifbar",
        "Hardware-Virtualisierung im BIOS/UEFI aktivieren und den Dienst-Benutzer in die Gruppe 'kvm' aufnehmen.",
        required=require_kvm))

    for binary in ("qemu-system-x86_64", "qemu-img"):
        found = _which(binary)
        checks.append(_check(
            "qemu" if binary == "qemu-system-x86_64" else "qemu_img", bool(found),
            found or f"{binary} nicht gefunden",
            "QEMU installieren (Zusatz-Modul 'VMs' im System-Bereich nachinstallieren)."))

    ovmf = vmfw.find_ovmf()
    checks.append(_check(
        "ovmf", ovmf is not None,
        str(ovmf[0]) if ovmf else "OVMF (UEFI-Firmware) nicht gefunden",
        "Paket 'ovmf' (Debian/Ubuntu) bzw. 'edk2-ovmf' installieren oder HH_VMS_OVMF_CODE/HH_VMS_OVMF_VARS setzen.",
        required=need_uefi))

    if network_mode == "bridged":
        bridge = settings.vms_bridge
        ok = _bridge_exists(bridge)
        checks.append(_check(
            "bridge", ok, f"Bridge {bridge} vorhanden" if ok else f"Bridge {bridge} fehlt",
            "Netzwerk-Bridge einrichten (HH_VMS_BRIDGE) oder die VM im isolierten Netz betreiben."))
    else:
        checks.append(_check("bridge", True, "isoliertes Netz — keine Bridge noetig", required=False))

    free = _free_disk_gb(settings.vms_dir)
    disk_ok = free >= need_disk_gb
    checks.append(_check(
        "disk", disk_ok, f"{free:.0f} GB frei, {need_disk_gb} GB benoetigt",
        f"Mindestens {need_disk_gb} GB freien Speicher unter {settings.vms_dir} schaffen."))

    mem = _mem_available_mb()
    ram_ok = mem >= need_ram_mb
    checks.append(_check(
        "ram", ram_ok, f"{mem} MB verfuegbar, {need_ram_mb} MB benoetigt",
        "RAM freigeben oder der VM weniger Arbeitsspeicher geben."))

    return {"ok": all(c["ok"] for c in checks if c["required"]), "checks": checks}
