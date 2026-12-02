"""Prozess-Verwaltung des externen GPU-Chromiums (Task db95246e): PID-Datei, Sperre, Beenden.

Ausgelagert aus _browser_gpu.py (Dateigröße). Sicherheits-Grundsätze (Review PR #863):
- PID-Datei und Log nur für den Dienst-Nutzer lesbar/schreibbar (0600) – UMask 0002 des Dienstes
  würde sie sonst gruppenbeschreibbar machen, und ``stop`` schickt Signale an die PID darin.
- Vor jedem Signal prüfen, dass die PID wirklich unser Chromium ist (``/proc/<pid>/cmdline``
  enthält das eigene ``--user-data-dir``), sonst würde eine fremde/recycelte PID getroffen.
- Beenden immer als Prozessgruppe (Chromium startet Kindprozesse), erst TERM, dann KILL.
"""
from __future__ import annotations

import contextlib
import fcntl
import os
import shutil
import signal
import time
from pathlib import Path

PROFILE_NAME = "gpu-profile"
_TERM_WAIT_S = 3.0


def profile_dir(dev_home: str) -> str:
    return os.path.join(dev_home, PROFILE_NAME)


def pid_file(dev_home: str) -> Path:
    return Path(dev_home) / "gpu-chromium.pid"


def write_private(path: Path, text: str) -> None:
    """Schreibt eine Datei mit Rechten 0600 (auch wenn sie schon mit anderen Rechten existierte)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(path, 0o600)


def open_private_log(path: Path):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.chmod(path, 0o600)
    return os.fdopen(fd, "ab")


@contextlib.contextmanager
def start_lock(dev_home: str, wait_s: float | None = None):
    """Serialisiert prüfen→starten (zwei gleichzeitige Werkzeug-Aufrufe starten sonst zwei Chromium).

    wait_s=None: beliebig lange warten. Sonst höchstens so lange – danach läuft der Block ohne Sperre
    weiter (Herunterfahren darf nie an einer hängenden Sperre scheitern)."""
    os.makedirs(dev_home, exist_ok=True)
    fd = os.open(os.path.join(dev_home, "gpu-chromium.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    locked = False
    try:
        if wait_s is None:
            fcntl.flock(fd, fcntl.LOCK_EX)
            locked = True
        else:
            end = time.monotonic() + wait_s
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
                except OSError:
                    if time.monotonic() >= end:
                        break
                    time.sleep(0.05)
        yield
    finally:
        try:
            if locked:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _is_our_chromium(pid: int, dev_home: str) -> bool:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return False  # weg, Zombie (leere cmdline wäre ebenfalls kein Treffer) oder nicht lesbar
    return f"--user-data-dir={profile_dir(dev_home)}".encode() in raw


def running_pid(dev_home: str) -> int | None:
    """PID des eigenen, lebenden GPU-Chromiums – sonst None (fremde/tote/recycelte PID zählt nicht)."""
    try:
        pid = int(pid_file(dev_home).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    if pid <= 1 or not _is_our_chromium(pid, dev_home):
        return None
    return pid


def _gone(pid: int) -> bool:
    with contextlib.suppress(ChildProcessError, OSError):
        os.waitpid(pid, os.WNOHANG)  # eigenes Kind einsammeln, sonst bleibt ein Zombie "lebendig"
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return True
    return stat.rsplit(")", 1)[1].split()[0] == "Z"


def terminate(pid: int) -> bool:
    """TERM, dann KILL an die Prozessgruppe (Chromium-Kinder). True, wenn etwas signalisiert wurde."""
    try:
        pgid = os.getpgid(pid)
    except ProcessLookupError:
        return False
    # Nur die eigene Gruppe treffen: wir starten mit start_new_session, also pgid == pid.
    send = (lambda s: os.killpg(pgid, s)) if pgid == pid else (lambda s: os.kill(pid, s))
    signalled = False
    for sig, wait in ((signal.SIGTERM, _TERM_WAIT_S), (signal.SIGKILL, 1.0)):
        try:
            send(sig)
            signalled = True
        except ProcessLookupError:
            return signalled
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            if _gone(pid):
                return signalled
            time.sleep(0.05)
    return signalled


def cleanup_files(dev_home: str) -> None:
    """PID-Datei und Profil (Cookies/Logins der Agentensitzungen) entfernen."""
    with contextlib.suppress(OSError):
        pid_file(dev_home).unlink()
    shutil.rmtree(profile_dir(dev_home), ignore_errors=True)


def stop_gpu_chromium(dev_home: str) -> bool:
    """Beendet das GPU-Chromium und löscht PID-Datei + Profil. True, wenn ein Prozess beendet wurde.

    Läuft unter der Startsperre (begrenzt wartend): ein gerade startendes ``ensure`` wird abgewartet,
    statt dass sein Chromium nach dem Stop verwaist."""
    with start_lock(dev_home, wait_s=15.0):
        pid = running_pid(dev_home)
        stopped = terminate(pid) if pid is not None else False
        if pid is not None or pid_file(dev_home).exists():
            cleanup_files(dev_home)
        return stopped
