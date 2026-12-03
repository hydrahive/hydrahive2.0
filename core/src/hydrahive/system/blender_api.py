"""Blender für Module: ein bpy-Skript ohne Oberfläche ausführen – gleiche Sandbox und GPU-Sperre wie `blender_run`.

Für Hintergrundarbeit in Modulen (z. B. 3D-Werkstatt: Modell druckfertig machen), wo es keinen Agenten-Aufruf gibt.
Die Bausteine (Aufruf, Sandbox, GPU-Sperre, Hilfsmodul ``hh_blender``) kommen aus ``tools/blender_run.py``; hier steht
nur die Schnittstelle ohne ``ToolContext``/``ToolResult``.

Sicherheit wie beim Werkzeug: Das Skript läuft immer in bubblewrap, ohne Netz; beschreibbar ist nur ``workspace``.
Modul-Skripte müssen nicht in den Workspace kopiert werden: ``read_only_dirs`` blendet Ordner schreibgeschützt ein –
erlaubt sind nur Ordner unter dem Modul-Verzeichnis (``settings.modules_dir``).
"""
from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from hydrahive.system import gpu_lock

MAX_ARGS = 32
MAX_ARG_CHARS = 4096


class BlenderUnavailable(RuntimeError):
    """Blender oder die Sandbox (bwrap) fehlt – es wird nichts ausgeführt."""


class BlenderInputError(ValueError):
    """Ungültige Eingabe (Pfad außerhalb, zu viele/lange Argumente, …)."""


@dataclass(frozen=True)
class BlenderRunResult:
    exit_code: int
    stdout_tail: str
    stderr_tail: str
    timed_out: bool
    duration_s: float

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


def _real(p: Path | str) -> Path:
    return Path(os.path.realpath(p))


def _inside(child: Path, parent: Path) -> bool:
    return child == parent or parent in child.parents


def _check_read_only(dirs: list[Path] | None) -> list[Path]:
    from hydrahive.settings import settings

    root = _real(settings.modules_dir)
    out: list[Path] = []
    for d in dirs or []:
        r = _real(d)
        if not r.is_dir() or not _inside(r, root) or r == root:
            raise BlenderInputError(f"{d} ist kein Ordner unter dem Modul-Verzeichnis")
        out.append(r)
    return out


def _check_script(script: Path, workspace: Path, ro: list[Path]) -> Path:
    s = _real(script)
    if s.suffix != ".py" or not s.is_file():
        raise BlenderInputError(f"{script} ist keine vorhandene .py-Datei")
    if not (_inside(s, workspace) or any(_inside(s, d) for d in ro)):
        raise BlenderInputError(f"{script} liegt weder im Workspace noch in einem freigegebenen Modul-Ordner")
    return s


def _check_args(args: list[str] | None) -> list[str]:
    args = list(args or [])
    if len(args) > MAX_ARGS or any(not isinstance(a, str) or len(a) > MAX_ARG_CHARS or "\0" in a for a in args):
        raise BlenderInputError(f"höchstens {MAX_ARGS} Text-Argumente mit je {MAX_ARG_CHARS} Zeichen")
    return args


async def run_script(*, workspace: Path, script: str | Path, owner: str, args: list[str] | None = None,
                     blend_file: Path | None = None, device: Literal["gpu", "cpu"] = "cpu",
                     timeout: int = 300, read_only_dirs: list[Path] | None = None) -> BlenderRunResult:
    """bpy-Skript ausführen. ``script``: Code (str) oder Pfad (Workspace bzw. freigegebener Modul-Ordner).

    Wirft :class:`BlenderUnavailable`, :class:`BlenderInputError` oder :class:`gpu_lock.GpuBusy`.
    """
    import time

    from hydrahive.tools import blender_run as br

    if not br.is_installed():
        raise BlenderUnavailable("Blender ist nicht installiert (System → Erweiterungen → „3D / Blender“).")
    if not br.sandbox.available():
        raise BlenderUnavailable(br.sandbox.UNAVAILABLE)
    if device not in ("gpu", "cpu"):
        raise BlenderInputError("device ist gpu oder cpu")
    ws = _real(workspace)
    if not ws.is_dir():
        raise BlenderInputError(f"{workspace} ist kein Ordner")
    ro = _check_read_only(read_only_dirs)
    script_args = _check_args(args)
    timeout = max(1, min(int(timeout), br.MAX_TIMEOUT))
    blend = None
    if blend_file is not None:
        blend = _real(blend_file)
        if blend.suffix != ".blend" or not blend.is_file() or not _inside(blend, ws):
            raise BlenderInputError(f"{blend_file} ist keine .blend-Datei im Workspace")

    work = ws / br.WORK_DIR
    work.mkdir(parents=True, exist_ok=True)
    (work / "hh_blender.py").write_text(br.PRELUDE, encoding="utf-8")
    temp = None
    if isinstance(script, str):
        if len(script) > br.MAX_SCRIPT_CHARS:
            raise BlenderInputError(f"Skript länger als {br.MAX_SCRIPT_CHARS} Zeichen")
        temp = path = work / f"mod-{uuid.uuid4().hex[:12]}.py"
        temp.write_text(script, encoding="utf-8")
    else:
        path = _check_script(Path(script), ws, ro)

    started = time.monotonic()
    try:
        argv = br.build_argv(ws, ws, blend, path, gpu=device == "gpu", read_only=ro, script_args=script_args)
        if device == "gpu":
            async with gpu_lock.lease(owner, max_wait_s=br.QUEUE_WAIT_S, extra_busy=gpu_lock.comfyui_busy):
                res = await br._run(argv, ws, timeout)
        else:
            res = await br._run(argv, ws, timeout)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return BlenderRunResult(exit_code=res.exit_code, stdout_tail=br._tail(res.stdout), stderr_tail=br._tail(res.stderr),
                            timed_out=bool(res.timed_out), duration_s=round(time.monotonic() - started, 2))
