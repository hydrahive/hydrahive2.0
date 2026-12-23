"""GPU-Modus für dev-browser (Task db95246e, Teil 1).

Belegt (siehe _work/r1-gpu-notes.md): dev-browser reicht beim Starten des
Daemon-Chromiums keine Flags/Env durch (daemon.mjs launchPersistentContext
bekommt nur headless/viewport/ignoreHTTPSErrors/timeout). Der einzige Weg zu
GPU-Flags ist daher, Chromium **extern** mit diesen Flags zu starten und
dev-browser per ``--connect http://127.0.0.1:<port>`` andocken zu lassen
(--connect ist reines CDP-Verbinden, startet selbst nichts).

Dieses Modul kapselt nur das Starten/Finden/Prüfen des externen GPU-Chromiums.
Das Andocken in web_browser.py selbst ist Teil 2 (nicht hier).

GPU-Flags sind ANNAHME (allgemeines Chromium-Wissen, nicht aus diesem
Quelltext belegt) – von Till auf der .2 mit echter NVIDIA-GPU zu verifizieren.
"""
from __future__ import annotations

import contextlib
import logging
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from hydrahive.tools._browser_gpu_proc import (
    cleanup_files,
    open_private_log,
    pid_file,
    profile_dir,
    running_pid,
    start_lock,
    stop_gpu_chromium,
    terminate,
    write_private,
)

__all__ = ["ensure_gpu_chromium", "stop_gpu_chromium", "mode", "connect_failed", "default_dev_home"]

logger = logging.getLogger(__name__)

_START_TIMEOUT_S = 10.0
_POLL_INTERVAL_S = 0.2

# ANNAHME – von Till auf .2 zu verifizieren (kein lokaler GPU-Test möglich,
# nvidia-smi meldet hier "Failed to initialize NVML"). Playwright selbst setzt
# beim headless-Start nur --enable-unsafe-swiftshader und --no-sandbox
# (playwright-core/lib/server/chromium/chromium.js), keine ANGLE/Vulkan-Flags.
GPU_FLAGS = (
    "--headless=new",
    "--use-gl=angle",
    "--use-angle=gl",
    "--ignore-gpu-blocklist",
    "--enable-gpu-rasterization",
    # --no-sandbox: Playwright setzt es beim bisherigen headless-Start ebenfalls
    # (chromium.js ~Z.291, solange chromiumSandbox != true) – hier also KEINE Verschlechterung.
    # Mit HH_BROWSER_GPU_SANDBOX=on weglassen (braucht funktionierende User-Namespaces,
    # auf der .2 zu testen; ANNAHME, nicht geprüft).
    "--no-sandbox",
    "--no-first-run",
)


def default_dev_home() -> str:
    """Gleicher Pfad wie in tools/web_browser.py (eigenes, beschreibbares HOME des dev-browser)."""
    return os.path.expanduser("~/.config/hh-dev-browser-home")


def mode() -> str:
    """Liest HH_BROWSER_GPU: 'off' (Default), 'auto' oder 'on'.

    Unbekannter Wert → 'off' + Warnung (fail-safe: kein ungewollter GPU-Start).
    """
    raw = (os.environ.get("HH_BROWSER_GPU") or "off").strip().lower()
    if raw in ("off", "auto", "on"):
        return raw
    logger.warning("HH_BROWSER_GPU=%r unbekannt, falle auf 'off' zurück", raw)
    return "off"


def gpu_available(env: dict | None = None) -> bool:
    """True, wenn eine GPU vermutet wird. Prüft HH_NVIDIA_DEV (Default
    /dev/nvidiactl), sonst `nvidia-smi -L`. Beide per env/PATH testbar."""
    environ = env if env is not None else os.environ
    dev_path = environ.get("HH_NVIDIA_DEV", "/dev/nvidiactl")
    if os.path.exists(dev_path):
        return True
    try:
        result = subprocess.run(
            ["nvidia-smi", "-L"],
            capture_output=True,
            timeout=5,
            env=dict(environ),
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def find_chrome(dev_home: str) -> Path | None:
    """Findet das neueste volle Chromium-Binary (NICHT chrome-headless-shell)
    unter <dev_home>/.cache/ms-playwright/chromium-*/chrome-linux64/chrome."""
    cache_dir = Path(dev_home) / ".cache" / "ms-playwright"
    if not cache_dir.is_dir():
        return None
    candidates = []
    for entry in cache_dir.glob("chromium-*"):
        if not entry.is_dir() or entry.name.startswith("chromium_headless_shell"):
            continue
        chrome = entry / "chrome-linux64" / "chrome"
        if chrome.is_file() and os.access(chrome, os.X_OK):
            candidates.append(chrome)
    if not candidates:
        return None
    # Neueste Version zuerst (Verzeichnisname chromium-<buildnummer>).
    candidates.sort(key=lambda p: p.parent.parent.name, reverse=True)
    return candidates[0]


def build_args(dev_home: str, port: int) -> list[str]:
    """Baut die vollständige Argumentliste für den externen Chromium-Start.

    port=0 → Chromium wählt selbst einen freien Port und schreibt ihn nach
    ``<profil>/DevToolsActivePort`` (Profil ist 0700): kein fester, vorhersagbarer Port,
    und der Port gehört nachweislich zu *unserem* Prozess (kein Port-Squatting).
    """
    args = [f for f in GPU_FLAGS if not (f == "--no-sandbox" and _sandbox_wanted())]
    args.append("--remote-debugging-address=127.0.0.1")
    args.append(f"--remote-debugging-port={port}")
    args.append(f"--user-data-dir={profile_dir(dev_home)}")
    args.append("about:blank")
    return args


def _sandbox_wanted() -> bool:
    """HH_BROWSER_GPU_SANDBOX=on → Chromium-Sandbox behalten (kein --no-sandbox). Default aus
    (wie der bisherige Playwright-Start); nötig sind dafür funktionierende User-Namespaces."""
    return (os.environ.get("HH_BROWSER_GPU_SANDBOX") or "").strip().lower() in ("on", "1", "true")


def _cdp_url(port: int) -> str:
    return f"http://127.0.0.1:{port}"


def _cdp_reachable(port: int, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(f"{_cdp_url(port)}/json/version", timeout=timeout):
            return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _active_port(dev_home: str) -> int | None:
    """Liest den tatsächlichen Debug-Port aus <profil>/DevToolsActivePort (erste Zeile)."""
    try:
        first = (Path(profile_dir(dev_home)) / "DevToolsActivePort").read_text(encoding="utf-8").splitlines()[0]
        port = int(first.strip())
    except (OSError, ValueError, IndexError):
        return None
    return port if 0 < port < 65536 else None


def _port() -> int:
    """Gewünschter Port: Default 0 (zufällig). HH_BROWSER_GPU_PORT erzwingt einen festen Port."""
    try:
        return int(os.environ.get("HH_BROWSER_GPU_PORT") or 0)
    except ValueError:
        return 0


def connect_failed(cdp_url: str, stderr: str) -> bool:
    """True, wenn ``dev-browser --connect`` selbst am Andocken scheiterte (→ Rückfall auf --headless).

    Nur wenn die Fehlermeldung den CDP-Endpunkt (host:port) nennt. Ein Seitenfehler wie
    ``net::ERR_CONNECTION_REFUSED at http://localhost:3000`` darf das Skript nicht ein zweites Mal laufen lassen.
    """
    endpoint = cdp_url.split("//", 1)[-1].lower()
    low = (stderr or "").lower()
    return endpoint in low and any(s in low for s in ("econnrefused", "connectovercdp", "websocket", "connect"))


def _fallback(current_mode: str, reason: str) -> None:
    """Loggt den Rückfall auf Software-Rendering (on: Warnung, auto: Info)."""
    msg = "HH_BROWSER_GPU=%s, %s — bleibe bei Software-Renderer"
    if current_mode == "on":
        logger.warning(msg, current_mode, reason)
    else:
        logger.info(msg, current_mode, reason)


def ensure_gpu_chromium(
    dev_home: str,
    *,
    popen: callable = subprocess.Popen,
    gpu_check: callable = gpu_available,
    chrome_finder: callable = find_chrome,
    reachable: callable = _cdp_reachable,
) -> str | None:
    """Stellt sicher, dass ein GPU-Chromium läuft; liefert die CDP-URL oder None.

    off:  liefert immer None, startet nichts (Software-Fallback bleibt aktiv).
    auto: nur wenn GPU vermutet UND Chrome-Binary gefunden – sonst None + Info-Log.
    on:   wie auto, aber bei Fehlschlag eine Warnung statt Info (Nutzer wollte GPU).

    Prüfen→starten läuft unter einer Dateisperre (gleichzeitige Aufrufe starten nie zwei Chromium).
    Ein Chromium, das nicht antwortet, wird beendet (nie verwaist), bevor ein neues startet.
    """
    current_mode = mode()
    if current_mode == "off":
        return None
    with start_lock(dev_home):
        return _ensure_locked(dev_home, current_mode, popen, gpu_check, chrome_finder, reachable)


def _ensure_locked(dev_home, current_mode, popen, gpu_check, chrome_finder, reachable) -> str | None:
    pid = running_pid(dev_home)
    if pid is not None:
        port = _active_port(dev_home)
        if port is not None and reachable(port):
            logger.info("GPU-Chromium läuft bereits (PID %d, Port %d) — wiederverwendet", pid, port)
            return _cdp_url(port)
        logger.warning("GPU-Chromium (PID %d) antwortet nicht — wird beendet und neu gestartet", pid)
        terminate(pid)
        cleanup_files(dev_home)

    if not gpu_check():
        _fallback(current_mode, "keine GPU gefunden")
        return None
    chrome = chrome_finder(dev_home)
    if chrome is None:
        _fallback(current_mode, "kein volles Chromium-Binary gefunden")
        return None

    # Eigenes HOME/TMPDIR wie beim dev-browser: /home/hydrahive ist unter ProtectHome nur lesbar.
    tmp_dir = os.path.join(dev_home, "tmp")
    os.makedirs(tmp_dir, mode=0o700, exist_ok=True)
    env = {**os.environ, "HOME": dev_home, "TMPDIR": tmp_dir}
    os.makedirs(profile_dir(dev_home), mode=0o700, exist_ok=True)
    with contextlib.suppress(OSError):  # alter Port einer früheren Instanz darf nicht gelesen werden
        (Path(profile_dir(dev_home)) / "DevToolsActivePort").unlink()
    want = _port()
    with open_private_log(Path(dev_home) / "gpu-chromium.log") as log_fh:
        proc = popen(
            [str(chrome), *build_args(dev_home, want)],
            stdout=log_fh,
            stderr=log_fh,
            start_new_session=True,
            env=env,
        )
    write_private(pid_file(dev_home), str(proc.pid))

    deadline = time.monotonic() + _START_TIMEOUT_S
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            logger.warning("GPU-Chromium (PID %d) ist sofort beendet (exit %s), siehe gpu-chromium.log", proc.pid, proc.poll())
            break
        port = want or _active_port(dev_home)
        if port and reachable(port):
            logger.info("GPU-Chromium gestartet (PID %d, Port %d)", proc.pid, port)
            return _cdp_url(port)
        time.sleep(_POLL_INTERVAL_S)
    else:
        logger.warning("GPU-Chromium (PID %d) antwortet nach %.0fs nicht auf /json/version", proc.pid, _START_TIMEOUT_S)
    terminate(proc.pid)
    cleanup_files(dev_home)
    return None


if __name__ == "__main__":
    # Diagnose (--check): ausgelagert in _browser_gpu_check.py (Dateigröße).
    import sys

    if "--check" not in sys.argv:
        print("Nutzung: python -m hydrahive.tools._browser_gpu --check", file=sys.stderr)
        raise SystemExit(1)
    from hydrahive.tools._browser_gpu_check import main as _check_main

    _check_main()
