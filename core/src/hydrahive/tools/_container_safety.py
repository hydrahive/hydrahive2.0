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

# Roh-Einstellungen geben dem Container direkten Zugriff an incus/LXC vorbei (raw.lxc: Mounts/Capabilities,
# raw.idmap: Host-UIDs, raw.apparmor/raw.seccomp: Schutz aus) – Security-Review #903 B3.
_UNSAFE_CONFIG_PREFIXES = ("raw.",)
# security.nesting bleibt erlaubt: containers/incus_client.py setzt es für JEDEN Container (systemd bootet sonst nicht),
# unprivilegiert+nesting ist dort der vorgesehene sichere Standard.
_TRUE_IS_UNSAFE = frozenset({"security.privileged"})


def _is_port_forward(dev: dict) -> bool:
    """HydraHive-Portfreigabe (containers/ports.py → incus_client.add_proxy_device): `nat=true`, beide Enden TCP/UDP.
    Kernel-DNAT, kein Prozess auf dem Host, kein Host-Socket im Container. `unix:`-Enden (z. B. der incus-Socket) oder
    ein proxy ohne nat (Forkproxy-Prozess auf dem Host) bleiben unsicher."""
    def net(v: object) -> bool:
        return isinstance(v, str) and v.split(":", 1)[0] in ("tcp", "udp")
    return str(dev.get("nat", "")).strip().lower() == "true" and net(dev.get("listen")) and net(dev.get("connect"))


PRIVILEGED = "privileged"          # nur dieser Grund lässt sich je Container per Admin-Freigabe überstimmen (072)
UNSAFE = "unsafe"                  # Host-Geräte, raw.*, Prüfung fehlgeschlagen – nie überstimmbar


def check(name: str) -> str | None:
    """None = sicher. Sonst PRIVILEGED (nur security.privileged=true) oder UNSAFE (alles andere, fail-closed)."""
    cfg = _expanded_config(name)
    if cfg is None:
        return UNSAFE
    config = cfg.get("config") or {}
    devices = cfg.get("devices") or {}
    if not isinstance(config, dict) or not isinstance(devices, dict):
        return UNSAFE
    if any(str(k).startswith(_UNSAFE_CONFIG_PREFIXES) for k in config):
        return UNSAFE
    # Allowlist der Gerätetypen (Security-Review #903 B3): unix-block/-char, proxy zu Host-Sockets, usb, pci, gpu, tpm
    # u. a. reichen Host-Ressourcen durch → unsicher. Erlaubt: nic, disk mit `pool` (Root-Disk, Storage-Volume) oder
    # ohne `source`, HydraHive-Portfreigaben (proxy mit nat=true). Ohne `pool` ist `source` ein Host-Pfad = unsicher.
    for dev in devices.values():
        if not isinstance(dev, dict):
            return UNSAFE
        kind = dev.get("type")
        if kind == "nic" or (kind == "disk" and (dev.get("pool") or not dev.get("source"))):
            continue
        if kind == "proxy" and _is_port_forward(dev):
            continue
        return UNSAFE
    if any(str(config.get(k, "")).strip().lower() == "true" for k in _TRUE_IS_UNSAFE):
        return PRIVILEGED
    return None


def is_unsafe(name: str) -> bool:
    """True bei jedem Befund (auch privilegiert). Für die Freigabe je Container: `check()` + `_container_assign`."""
    return check(name) is not None


def _expanded_config(name: str) -> dict | None:
    """`incus config show --expanded` als dict (auch Werte aus Profilen), None bei jedem Fehler."""
    incus = shutil.which("incus")
    if not incus:
        return None
    try:
        r = subprocess.run([incus, "config", "show", "--expanded", name], capture_output=True, text=True, timeout=10,
                           check=False)
    except (OSError, subprocess.SubprocessError):
        logger.warning("container_safety: incus config show %s fehlgeschlagen (Ausnahme)", name)
        return None
    if r.returncode != 0:
        logger.warning("container_safety: incus config show %s fehlgeschlagen (rc=%s)", name, r.returncode)
        return None
    try:
        cfg = yaml.safe_load(r.stdout) or {}
    except yaml.YAMLError:
        logger.warning("container_safety: incus config show %s lieferte kein gültiges YAML", name)
        return None
    return cfg if isinstance(cfg, dict) else None
