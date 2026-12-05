from __future__ import annotations

import asyncio
import logging
import os
import shutil
import signal
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Protocol

logger = logging.getLogger(__name__)

# Agenten-Shell läuft in bash, nicht im default /bin/sh (dash). LLMs generieren
# ständig Bashisms (`[[ ]]`, Prozesssubstitution, Arrays) — in dash failen die
# mit kryptischen Syntaxfehlern. Fallback auf den Shell-Default, falls bash fehlt
# (minimale Container), damit shell_exec nie ganz bricht.
_BASH = shutil.which("bash")


@dataclass
class LaunchResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    # Ausgabe über READ_LIMIT: hier liegt die volle Fassung (Datei im Workspace), stdout/stderr = nur das Ende
    stdout_file: str | None = None
    stderr_file: str | None = None


class Launcher(Protocol):
    """Spawns a subprocess. Implementations decide on isolation level."""

    async def run(
        self,
        cmd: str,
        cwd: Path,
        timeout: int = 60,
        env: dict | None = None,
    ) -> LaunchResult: ...


#: Höchstens so viele Bytes je Strom werden in den Speicher gelesen (das Ende). Darüber wird die volle Ausgabe
#: als Datei im Workspace abgelegt (Ziel review-dez-2026.md, Auftrag 3 G4).
READ_LIMIT = 2 * 1024 * 1024
#: Ablage der vollen Ausgaben im Workspace; nur die letzten KEEP_FILES Dateien bleiben.
OUTPUT_DIR = Path(".hydrahive") / "shell-output"
KEEP_FILES = 20


def _save_full(f: IO[bytes], cwd: Path, run_id: str, name: str) -> str | None:
    """Temp-Datei streamend (ohne sie in den RAM zu laden) nach <cwd>/.hydrahive/shell-output kopieren."""
    try:
        target_dir = cwd / OUTPUT_DIR
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"{run_id}.{name}.log"
        f.seek(0)
        with open(target, "wb") as dst:
            shutil.copyfileobj(f, dst)
        old = sorted(target_dir.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[KEEP_FILES:]
        for p in old:
            p.unlink(missing_ok=True)
        return str(target)
    except OSError:
        logger.warning("shell_exec: volle Ausgabe nicht speicherbar", exc_info=True)
        return None


def _read(f: IO[bytes], cwd: Path | None = None, run_id: str = "", name: str = "") -> tuple[str, str | None]:
    """(Text, Pfad der vollen Datei oder None). Über READ_LIMIT nur das Ende lesen."""
    size = f.seek(0, os.SEEK_END)
    if size <= READ_LIMIT:
        f.seek(0)
        return f.read().decode("utf-8", errors="replace"), None
    path = _save_full(f, cwd, run_id, name) if cwd is not None else None
    f.seek(size - READ_LIMIT)
    tail = f.read(READ_LIMIT).decode("utf-8", errors="replace")
    where = f"volle Ausgabe: {path}" if path else "volle Ausgabe nicht gespeichert"
    return f"[… {size - READ_LIMIT} Bytes am Anfang ausgelassen, {where} …]\n{tail}", path


def _kill_group(pgid: int) -> None:
    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        pass  # Gruppe schon leer


async def _spawn_or_kill(spawn) -> asyncio.subprocess.Process:
    """Prozess starten; ein Stopp WÄHREND des Starts beendet trotzdem die ganze Gruppe.

    Ohne das gab es beim Stopp noch kein `proc`: asyncio/uvloop beenden dann nur die bash selbst (`proc.close()`),
    ihre Kinder liefen verwaist weiter. Unter Last reichen dafür wenige Millisekunden – Ursache des Wackeltests
    `test_stopp_beendet_den_befehl[uvloop]` (CI, 14.11.2026)."""
    task = asyncio.ensure_future(spawn)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        try:
            proc = await task              # Start zu Ende laufen lassen, damit die Gruppe bekannt ist
        except BaseException:
            raise asyncio.CancelledError from None
        _kill_group(proc.pid)
        raise


class DevLauncher:
    """Spawns subprocesses as the service user inside `cwd`.

    This is the production launcher. Privilege-separation per Agent (systemd-run
    + dedicated users) is out of scope for the project's threat-model (home-lab,
    trusted agents with intentional full tool access).

    Hintergrundprozesse (`cmd &`, Task 8c57e26f):
    - Ausgabe geht in temporäre Dateien, nicht in Pipes. Der Server läuft mit
      uvloop, und uvloop gibt dem Kind Kopien seiner Ausgabe-Sockets als weitere
      Deskriptoren mit (auch mit close_fds). Ein Hintergrundprozess erbt sie trotz
      `> /dev/null` und `setsid`, communicate() wartete dann bis zu seinem Ende
      bzw. zum Timeout und stürzte dort mit ProcessLookupError ab.
    - Bekannte Grenze: Ein Hintergrundprozess OHNE Umleitung schreibt nach dem
      Ende von bash in die schon gelöschte Temp-Datei weiter, bis er endet.
      Lange Läufe deshalb mit `> log 2>&1` starten.
    - Es wird auf das Ende von bash gewartet. Hintergrundprozesse laufen danach
      weiter, ihre spätere Ausgabe wird nicht mehr eingesammelt.
    - Jeder Befehl bekommt eine eigene Prozessgruppe (nicht die des Servers).
      Beim Timeout und beim Stoppen des Laufs (CancelledError) wird die ganze
      Gruppe beendet. Mit `setsid` Gestartetes überlebt.
    """

    async def run(
        self,
        cmd: str,
        cwd: Path,
        timeout: int = 60,
        env: dict | None = None,
    ) -> LaunchResult:
        cwd.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            proc = await _spawn_or_kill(asyncio.create_subprocess_shell(
                cmd,
                cwd=str(cwd),
                env=env,
                executable=_BASH,
                stdout=out,
                stderr=err,
                start_new_session=True,
            ))
            try:
                await asyncio.wait_for(proc.wait(), timeout=timeout)
            except asyncio.CancelledError:
                # Lauf gestoppt (Stopp-Knopf, abgebrochener Hintergrund-Auftrag):
                # Befehl samt Kindern beenden, sonst läuft er verwaist weiter.
                _kill_group(proc.pid)
                raise
            except asyncio.TimeoutError:
                _kill_group(proc.pid)
                await proc.wait()
                timed_out = True
            else:
                timed_out = False
            run_id = uuid.uuid4().hex[:12]
            stdout, stdout_file = _read(out, cwd, run_id, "stdout")
            stderr, stderr_file = _read(err, cwd, run_id, "stderr")
            if timed_out:                  # bisherige Ausgabe mitgeben, Hinweis ans Ende von stderr
                stderr = f"{stderr.rstrip(chr(10))}\nTimeout nach {timeout}s".lstrip("\n")
            return LaunchResult(
                exit_code=-1 if timed_out else (proc.returncode or 0),
                stdout=stdout,
                stderr=stderr,
                timed_out=timed_out,
                stdout_file=stdout_file,
                stderr_file=stderr_file,
            )


_default: Launcher = DevLauncher()


def get_launcher() -> Launcher:
    return _default


def set_launcher(launcher: Launcher) -> None:
    global _default
    _default = launcher
