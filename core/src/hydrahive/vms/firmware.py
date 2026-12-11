"""UEFI-Firmware (OVMF) fuer VMs: Fundort, pro-VM-NVRAM, Fehlertyp.

OVMF besteht aus zwei Teilen: CODE (nur lesen, geteilt) und VARS (schreibbar,
Boot-Eintraege des Gasts). Jede UEFI-VM bekommt beim ersten Start eine eigene
Kopie der VARS-Vorlage — die wird danach nie mehr ueberschrieben.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from hydrahive.settings import settings
from hydrahive.vms.models import VM

# (CODE, VARS) — erste Kombination, bei der beide Dateien existieren.
_CANDIDATES: list[tuple[Path, Path]] = [
    (Path("/usr/share/OVMF/OVMF_CODE_4M.fd"), Path("/usr/share/OVMF/OVMF_VARS_4M.fd")),
    (Path("/usr/share/OVMF/OVMF_CODE.fd"), Path("/usr/share/OVMF/OVMF_VARS.fd")),
    (Path("/usr/share/edk2/ovmf/OVMF_CODE.fd"), Path("/usr/share/edk2/ovmf/OVMF_VARS.fd")),
    (Path("/usr/share/edk2/x64/OVMF_CODE.4m.fd"), Path("/usr/share/edk2/x64/OVMF_VARS.4m.fd")),
    (Path("/usr/share/edk2-ovmf/x64/OVMF_CODE.fd"), Path("/usr/share/edk2-ovmf/x64/OVMF_VARS.fd")),
    (Path("/usr/share/qemu/OVMF_CODE.fd"), Path("/usr/share/qemu/OVMF_VARS.fd")),
]


class FirmwareError(RuntimeError):
    def __init__(self, code: str, **params):
        super().__init__(f"{code}: {params}")
        self.code = code
        self.params = params


def find_ovmf() -> tuple[Path, Path] | None:
    """(CODE, VARS) oder None. Env HH_VMS_OVMF_CODE/HH_VMS_OVMF_VARS hat Vorrang."""
    env_code = os.environ.get("HH_VMS_OVMF_CODE", "").strip()
    env_vars = os.environ.get("HH_VMS_OVMF_VARS", "").strip()
    if env_code and env_vars:
        code, vars_ = Path(env_code), Path(env_vars)
        if code.is_file() and vars_.is_file():
            return code, vars_
    for code, vars_ in _CANDIDATES:
        if code.is_file() and vars_.is_file():
            return code, vars_
    return None


def nvram_path(vm_id: str) -> Path:
    return settings.vms_dir / "nvram" / f"{vm_id}.fd"


def ensure_nvram(vm: VM) -> Path | None:
    """Legt die NVRAM-Kopie an (nur uefi, nur wenn sie fehlt). bios -> None."""
    if vm.firmware != "uefi":
        return None
    target = nvram_path(vm.vm_id)
    if target.exists():
        return target
    found = find_ovmf()
    if found is None:
        raise FirmwareError("ovmf_missing")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(found[1], target)
    return target


def remove_nvram(vm_id: str) -> None:
    nvram_path(vm_id).unlink(missing_ok=True)
