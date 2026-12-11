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
    """Portweiterleitung tcp/udp ↔ tcp/udp mit Host-Seite als Lauscher (Standard ``bind=host``): mit ``nat=true``
    (HydraHive-Portfreigaben, containers/ports.py) oder ohne (Forkproxy, z. B. private Testseite über 127.0.0.1:<port>
    → Container). Der Container bekommt dadurch nichts vom Host. Unsicher bleiben ``unix:``-Enden (z. B. der
    incus-Socket) und ``bind=instance`` (dann lauscht der Container und verbindet sich zum HOST – damit erreicht er
    Dienste, die nur auf dem Server lauschen)."""
    def net(v: object) -> bool:
        return isinstance(v, str) and v.split(":", 1)[0] in ("tcp", "udp")
    return str(dev.get("bind") or "host").strip().lower() == "host" and net(dev.get("listen")) and net(dev.get("connect"))


PRIVILEGED = "privileged"          # nur dieser Grund lässt sich je Container per Admin-Freigabe überstimmen (072)
UNSAFE = "unsafe"                  # Host-Geräte, raw.*, Prüfung fehlgeschlagen – nie überstimmbar


def explain(name: str) -> tuple[str | None, str]:
    """(Befund, Grund in Klartext) – Befund None = sicher, PRIVILEGED (per Admin-Freigabe überstimmbar) oder UNSAFE.
    Der Grund nennt das konkrete Gerät bzw. die Einstellung, damit niemand raten muss (Ticket #3 VPS 11.12.)."""
    cfg = _expanded_config(name)
    if cfg is None:
        return UNSAFE, "Container-Konfiguration nicht lesbar (incus config show fehlgeschlagen)"
    config = cfg.get("config") or {}
    devices = cfg.get("devices") or {}
    if not isinstance(config, dict) or not isinstance(devices, dict):
        return UNSAFE, "Container-Konfiguration hat ein unerwartetes Format"
    raw = sorted(str(k) for k in config if str(k).startswith(_UNSAFE_CONFIG_PREFIXES))
    if raw:
        return UNSAFE, "Einstellung " + ", ".join(raw) + " (umgeht die Container-Abschottung)"
    # Allowlist der Gerätetypen (Security-Review #903 B3): nic, disk mit `pool` (Root-Disk, Storage-Volume) oder ohne
    # `source`, Portweiterleitungen (_is_port_forward). Alles andere reicht Host-Ressourcen durch.
    for dev_name, dev in devices.items():
        if not isinstance(dev, dict):
            return UNSAFE, f"Gerät {dev_name}: unerwartetes Format"
        kind = dev.get("type")
        if kind == "nic" or (kind == "disk" and (dev.get("pool") or not dev.get("source"))):
            continue
        if kind == "proxy" and _is_port_forward(dev):
            continue
        if kind == "disk":
            return UNSAFE, f"Gerät {dev_name}: Server-Ordner {dev.get('source')} ist eingehängt"
        if kind == "proxy":
            return UNSAFE, (f"Gerät {dev_name}: Weiterleitung {dev.get('listen')} → {dev.get('connect')}"
                            f"{' (bind=instance)' if str(dev.get('bind') or '').lower() == 'instance' else ''}"
                            " verbindet den Container mit dem Server")
        return UNSAFE, f"Gerät {dev_name} vom Typ {kind} reicht Server-Hardware durch"
    if any(str(config.get(k, "")).strip().lower() == "true" for k in _TRUE_IS_UNSAFE):
        return PRIVILEGED, "Container ist privilegiert (root im Container = root auf dem Server)"
    return None, ""


def check(name: str) -> str | None:
    """None = sicher. Sonst PRIVILEGED (nur security.privileged=true) oder UNSAFE (alles andere, fail-closed)."""
    return explain(name)[0]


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
