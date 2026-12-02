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

import logging
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

logger = logging.getLogger(__name__)

_DEFAULT_PORT = 9333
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
    # --no-sandbox: im Container ohne eigenen User-Namespace meist nötig
    # (wie Playwright es auch setzt, chromium.js ~Z.282); auf der .2 ggf.
    # mit funktionierendem Sandbox-Setup weglassen – ANNAHME, nicht geprüft.
    "--no-sandbox",
    "--no-first-run",
)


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
    """Baut die vollständige Argumentliste für den externen Chromium-Start."""
    profile_dir = os.path.join(dev_home, "gpu-profile")
    args = list(GPU_FLAGS)
    args.append("--remote-debugging-address=127.0.0.1")
    args.append(f"--remote-debugging-port={port}")
    args.append(f"--user-data-dir={profile_dir}")
    args.append("about:blank")
    return args


def _pid_file(dev_home: str) -> Path:
    return Path(dev_home) / "gpu-chromium.pid"


def _cdp_url(port: int) -> str:
    return f"http://127.0.0.1:{port}"


def _cdp_reachable(port: int, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(f"{_cdp_url(port)}/json/version", timeout=timeout):
            return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _running_pid(dev_home: str) -> int | None:
    try:
        pid = int(_pid_file(dev_home).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return None
    return pid


def _port() -> int:
    try:
        return int(os.environ.get("HH_BROWSER_GPU_PORT") or _DEFAULT_PORT)
    except ValueError:
        return _DEFAULT_PORT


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
    """
    current_mode = mode()
    if current_mode == "off":
        return None

    port = _port()
    pid = _running_pid(dev_home)
    if pid is not None and reachable(port):
        logger.info("GPU-Chromium läuft bereits (PID %d, Port %d) — wiederverwendet", pid, port)
        return _cdp_url(port)

    if not gpu_check():
        _fallback(current_mode, "keine GPU gefunden")
        return None

    chrome = chrome_finder(dev_home)
    if chrome is None:
        _fallback(current_mode, "kein volles Chromium-Binary gefunden")
        return None

    os.makedirs(dev_home, exist_ok=True)
    log_path = Path(dev_home) / "gpu-chromium.log"
    args = build_args(dev_home, port)
    with open(log_path, "ab") as log_fh:
        proc = popen(
            [str(chrome), *args],
            stdout=log_fh,
            stderr=log_fh,
            start_new_session=True,
        )
    _pid_file(dev_home).write_text(str(proc.pid), encoding="utf-8")

    deadline = time.monotonic() + _START_TIMEOUT_S
    while time.monotonic() < deadline:
        if reachable(port):
            logger.info("GPU-Chromium gestartet (PID %d, Port %d)", proc.pid, port)
            return _cdp_url(port)
        time.sleep(_POLL_INTERVAL_S)

    logger.warning("GPU-Chromium (PID %d) antwortet nach %.0fs nicht auf /json/version", proc.pid, _START_TIMEOUT_S)
    return None


def stop_gpu_chromium(dev_home: str) -> bool:
    """Beendet einen laufenden GPU-Chromium (per PID-Datei). True, wenn etwas beendet wurde."""
    import signal

    pid = _running_pid(dev_home)
    if pid is None:
        return False
    cleaned = False
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.kill(pid, sig)
            cleaned = True
        except ProcessLookupError:
            break
        time.sleep(0.3)
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
    try:
        _pid_file(dev_home).unlink()
    except OSError:
        pass
    return cleaned


if __name__ == "__main__":
    # Diagnose (--check): ausgelagert in _browser_gpu_check.py (Dateigröße).
    import sys

    if "--check" not in sys.argv:
        print("Nutzung: python -m hydrahive.tools._browser_gpu --check", file=sys.stderr)
        raise SystemExit(1)
    from hydrahive.tools._browser_gpu_check import main as _check_main

    _check_main()
