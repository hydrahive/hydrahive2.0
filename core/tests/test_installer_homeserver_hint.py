"""Installer-Hinweis „für einen Homeserver gedacht“ (docs/specs/homeserver-hardware.md §5.4, Abnahme HW4).

Läuft die Installation auf einem Laptop (Akku), unter WSL oder auf dem Mac, steht vor dem Start eine Zeile.
Kein Abbruch, keine Frage. Getestet mit echtem bash gegen Fake-/sys und Fake-/proc (HH_SYS_ROOT, HH_PROC_VERSION).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

INSTALLER = Path(__file__).resolve().parents[2] / "installer"
LIB = INSTALLER / "lib" / "homeserver-hint.sh"
HINT = ("HydraHive ist für einen dauerhaft laufenden Homeserver gedacht – hier zum Ausprobieren. "
        "Ausbaustufen: https://github.com/hydrahive/hydrahive2.0/wiki/Hardware-und-Ausbaustufen")


def _sys(tmp: Path, *types: str) -> Path:
    root = tmp / "sys"
    shutil.rmtree(root, ignore_errors=True)
    for i, t in enumerate(types):
        d = root / "class" / "power_supply" / f"X{i}"
        d.mkdir(parents=True)
        (d / "type").write_text(t + "\n")
    root.mkdir(exist_ok=True)
    return root


def _proc(tmp: Path, text: str) -> Path:
    p = tmp / "version"
    p.write_text(text + "\n")
    return p


def _run(tmp: Path, cmd: str, *, sys_root: Path | None = None, proc: Path | None = None,
         os_name: str = "Linux") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", f'set -euo pipefail; source "$1"; {cmd}; echo "rc=$?"', "t", str(LIB)],
        capture_output=True, text=True,
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8",
             "HH_SYS_ROOT": str(sys_root or _sys(tmp)), "HH_PROC_VERSION": str(proc or _proc(tmp, "Linux version 6.8.0-45-generic")),
             "HH_HINT_OS": os_name})


def test_laptop_with_battery_shows_hint(tmp_path):
    r = _run(tmp_path, "hh_homeserver_hint", sys_root=_sys(tmp_path, "Mains", "Battery"))
    assert HINT in r.stdout and r.stdout.strip().endswith("rc=0"), r.stdout + r.stderr


def test_wsl_shows_hint_case_insensitive(tmp_path):
    for text in ("Linux version 5.15.153.1-microsoft-standard-WSL2", "Linux version 6.6 (user@host) wsl kernel"):
        r = _run(tmp_path, "hh_homeserver_hint", proc=_proc(tmp_path, text))
        assert HINT in r.stdout, text


def test_mac_always_shows_hint(tmp_path):
    r = _run(tmp_path, "hh_homeserver_hint", os_name="Darwin")
    assert HINT in r.stdout and "rc=0" in r.stdout


def test_normal_server_shows_nothing(tmp_path):
    r = _run(tmp_path, "hh_homeserver_hint", sys_root=_sys(tmp_path, "Mains", "USB"))
    assert "Homeserver" not in r.stdout and r.stdout.strip() == "rc=0", r.stdout + r.stderr


def test_server_without_power_supply_dir_shows_nothing(tmp_path):
    r = _run(tmp_path, "hh_homeserver_hint", sys_root=tmp_path / "gibt-es-nicht")
    assert r.stdout.strip() == "rc=0", r.stdout + r.stderr


def test_detection_functions(tmp_path):
    assert "yes" in _run(tmp_path, "hh_has_battery && echo yes", sys_root=_sys(tmp_path, "Battery")).stdout
    assert "yes" not in _run(tmp_path, "hh_has_battery && echo yes || true", sys_root=_sys(tmp_path, "Mains")).stdout
    assert "yes" in _run(tmp_path, "hh_hint_is_wsl && echo yes", proc=_proc(tmp_path, "x Microsoft y")).stdout


def test_hint_never_asks_or_aborts(tmp_path):
    r = _run(tmp_path, "hh_homeserver_hint </dev/null", sys_root=_sys(tmp_path, "Battery"))
    assert "rc=0" in r.stdout


def test_install_sh_and_install_mac_call_hint_early():
    sh = (INSTALLER / "install.sh").read_text()
    assert "lib/homeserver-hint.sh" in sh and sh.index("hh_homeserver_hint") < sh.index('log "Phase 1')
    mac = (INSTALLER / "install-mac.sh").read_text()
    assert "lib/homeserver-hint.sh" in mac and mac.index("hh_homeserver_hint") < mac.index('log "Phase 0')
