"""GET /api/vms/preflight — kann dieser Host VMs (ggf. UEFI) starten? (nur lesen)"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from hydrahive.api.middleware.auth import require_auth
from hydrahive.vms.preflight import run_preflight

router = APIRouter(prefix="/api/vms", tags=["vms"])


@router.get("/preflight")
def preflight(
    _auth: Annotated[tuple[str, str], Depends(require_auth)],
    need_disk_gb: Annotated[int, Query(ge=0, le=4096)] = 0,
    need_ram_mb: Annotated[int, Query(ge=0, le=1048576)] = 0,
    need_uefi: bool = False,
    network_mode: Annotated[str, Query(pattern="^(bridged|isolated)$")] = "bridged",
    require_kvm: bool = True,
) -> dict:
    return run_preflight(need_disk_gb=need_disk_gb, need_ram_mb=need_ram_mb,
                         need_uefi=need_uefi, network_mode=network_mode,
                         require_kvm=require_kvm)
