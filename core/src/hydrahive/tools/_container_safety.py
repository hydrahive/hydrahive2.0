"""Live-Sicherheitsprüfung eines incus-Containers für die Projekt-Agenten-Allowlist.

Etappe E1 (hydrahive2-modules/ziele/testbetrieb-projektagenten.md): Ein dem Projekt zugewiesener
Container ist nur dann ein zulässiges Ziel, wenn er NICHT `security.privileged=true` hat und KEIN
Host-Disk-Gerät durchreicht (`incus config device add <ct> r disk source=/ path=/h` wäre sonst root
am Host). Die DB kennt nur name/image/network_mode/cpu/ram – nicht `security.privileged` oder Geräte,
die der Nutzer per `incus config` nach dem Anlegen gesetzt hat. Deshalb lesen wir live
(`incus config show`), fail-closed: jeder Fehler (incus fehlt, Timeout, kaputtes YAML) gilt als
UNSICHER. Kein Cache über den Aufruf hinaus (Rechteentzug/Umkonfiguration wirkt beim nächsten Aufruf).
"""
from __future__ import annotations

import logging
import shutil
import subprocess

import yaml

logger = logging.getLogger(__name__)


def is_unsafe(name: str) -> bool:
    """True, wenn `name` privilegiert ist, ein Host-Disk-Gerät hat, oder die Prüfung fehlschlägt."""
    incus = shutil.which("incus")
    if not incus:
        return True
    try:
        r = subprocess.run(
            # --expanded: auch Werte aus Profilen (security.privileged oder Disk-Geräte im Profil)
            [incus, "config", "show", "--expanded", name], capture_output=True, text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        logger.warning("container_safety: incus config show %s fehlgeschlagen (Ausnahme)", name)
        return True
    if r.returncode != 0:
        logger.warning("container_safety: incus config show %s fehlgeschlagen (rc=%s)", name, r.returncode)
        return True
    try:
        cfg = yaml.safe_load(r.stdout) or {}
    except yaml.YAMLError:
        logger.warning("container_safety: incus config show %s lieferte kein gültiges YAML", name)
        return True
    if not isinstance(cfg, dict):
        return True
    config = cfg.get("config") or {}
    if isinstance(config, dict) and str(config.get("security.privileged", "")).strip().lower() == "true":
        return True
    devices = cfg.get("devices") or {}
    if not isinstance(devices, dict):
        return True
    for dev in devices.values():
        # Root-Disk hat `pool`, keine `source`. Mit `pool` UND `source` ist `source` ein Storage-Volume (sicher).
        # Ohne `pool` ist `source` ein Host-Pfad oder Host-Blockgerät → durchgereicht (`config device add … disk
        # source=/…`) = unsicher. Unbekannte Form (source ohne pool) gilt fail-closed als unsicher.
        if not isinstance(dev, dict):
            return True
        if dev.get("type") == "disk" and dev.get("source") and not dev.get("pool"):
            return True
    return False
