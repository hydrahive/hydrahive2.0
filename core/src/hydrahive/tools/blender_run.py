"""blender_run: Python-Skript (bpy) in Blender ausführen, ohne Oberfläche, in der Sandbox.

Voraussetzung: Zusatz-Modul „3D / Blender“ ist im System-Fenster installiert (installer/modules/73-blender.sh).
Sicherheit (fail-closed): Das Skript des Agenten läuft IMMER in der bubblewrap-Sandbox (unabhängig vom Schalter
HH_AGENT_SANDBOX der Shell): nur der eigene Workspace beschreibbar, Blender schreibgeschützt, kein Netz. Fehlt bwrap,
wird nichts ausgeführt. Die NVIDIA-Geräte werden nur für den GPU-Lauf durchgereicht.

GPU: ComfyUI und Blender teilen sich eine Karte; ein GPU-Render wartet, solange ein ComfyUI-Job läuft
(system/gpu_lock.py, Entscheidung Till 30.11.2026).
"""
from __future__ import annotations

import glob
import json
import logging
import os
import shlex
import uuid
from pathlib import Path

from hydrahive.system import gpu_lock
from hydrahive.system.blender_status import blender_exe, is_installed
from hydrahive.tools import _launcher_sandbox as sandbox
from hydrahive.tools._blender_prelude import PRELUDE
from hydrahive.tools._launcher import DevLauncher
from hydrahive.tools._path import PathOutsideWorkspace, safe_path
from hydrahive.tools.base import Tool, ToolContext, ToolResult

logger = logging.getLogger(__name__)

SANDBOX_BLENDER = "/opt/hh-blender"          # so heißt der Blender-Ordner IN der Sandbox
WORK_DIR = ".blender"                        # im Workspace: Hilfsmodul und Skript-Kopien
DEFAULT_TIMEOUT = 300
MAX_TIMEOUT = 1800
QUEUE_WAIT_S = 900.0
MAX_SCRIPT_CHARS = 200_000
TAIL_CHARS = 8000

_DESCRIPTION = (
    "Führt ein Python-Skript (bpy) in Blender aus, ohne Oberfläche: 3D-Szenen bauen, Modelle importieren und "
    "exportieren, Bilder und Turntables rendern (Cycles). Gib entweder `script` (Code) oder `script_path` (Datei im "
    "Workspace) an. Optional `blend_file` zum Öffnen einer .blend-Datei. Alles, was erzeugt werden soll, schreibt das "
    "Skript in den Workspace (relativer Pfad, z. B. bpy.context.scene.render.filepath = 'render.png'). Im Skript "
    "steht `import hh_blender; hh_blender.use_gpu()` bereit (stellt Cycles auf die NVIDIA-GPU). `device`: gpu "
    "(Standard, wartet, solange ComfyUI die Karte nutzt) oder cpu. Läuft in einer Sandbox ohne Netz. Braucht das "
    "Zusatz-Modul „3D / Blender“ (System → Erweiterungen)."
)
_SCHEMA = {
    "type": "object",
    "properties": {
        "script": {"type": "string", "description": "Python-Code (bpy), wird in Blender ausgeführt."},
        "script_path": {"type": "string", "description": "Alternativ: .py-Datei im Workspace."},
        "blend_file": {"type": "string", "description": "Optional: .blend-Datei im Workspace, die vorher geöffnet wird."},
        "device": {"type": "string", "enum": ["gpu", "cpu"], "description": "Standard gpu."},
        "timeout": {"type": "integer", "description": f"Sekunden Laufzeit (Standard {DEFAULT_TIMEOUT}, höchstens {MAX_TIMEOUT})."},
    },
}


def _nvidia_devices() -> list[str]:
    return sorted(p for p in glob.glob("/dev/nvidia*") if os.path.exists(p) and not os.path.isdir(p))


def build_argv(workspace: Path, cwd: Path, blend: Path | None, script: Path, *, gpu: bool,
               read_only: list[Path] | None = None, script_args: list[str] | None = None) -> list[str]:
    """bwrap-Aufruf (reine Funktion). Netz aus, Blender nur lesbar, GPU-Geräte nur bei ``gpu``.

    ``read_only``: weitere Ordner, schreibgeschützt eingeblendet (für Modul-Skripte, siehe system/blender_api.py).
    ``script_args``: landen hinter ``--`` und sind im Skript als ``sys.argv`` nach dem ``--`` lesbar."""
    ws = Path(os.path.realpath(workspace))
    argv = sandbox.sandbox_args(ws, cwd, read_only=read_only)
    argv += ["--unshare-net", "--ro-bind", str(Path(os.path.realpath(blender_exe().parent))), SANDBOX_BLENDER]
    if gpu:
        for dev in _nvidia_devices():
            argv += ["--dev-bind", dev, dev]
    boot = f"import sys; sys.path.insert(0, {json.dumps(str(ws / WORK_DIR))}); import hh_blender"
    argv += [f"{SANDBOX_BLENDER}/blender", "--factory-startup", "-noaudio", "-b"]
    if blend:
        argv.append(str(blend))
    argv += ["--python-exit-code", "1", "--python-expr", boot, "--python", str(script)]
    return argv + (["--", *script_args] if script_args else [])


def _tail(text: str) -> str:
    return text if len(text) <= TAIL_CHARS else "…[gekürzt]…\n" + text[-TAIL_CHARS:]


def _resolve_inputs(args: dict, ctx: ToolContext) -> tuple[Path | None, Path | None, str | None, str | None]:
    """(Skriptdatei, blend, Code, Fehler). Genau eine Quelle für das Skript."""
    code, spath = args.get("script"), (args.get("script_path") or "").strip()
    if bool(code) == bool(spath):
        return None, None, None, "Genau eines von `script` oder `script_path` angeben."
    if code and (not isinstance(code, str) or len(code) > MAX_SCRIPT_CHARS):
        return None, None, None, f"`script` muss Text sein (höchstens {MAX_SCRIPT_CHARS} Zeichen)."
    script = blend = None
    try:
        if spath:
            script = safe_path(ctx.workspace, spath)
            if script.suffix != ".py" or not script.is_file():
                return None, None, None, f"{spath} ist keine vorhandene .py-Datei im Workspace."
        bpath = (args.get("blend_file") or "").strip()
        if bpath:
            blend = safe_path(ctx.workspace, bpath)
            if blend.suffix != ".blend" or not blend.is_file():
                return None, None, None, f"{bpath} ist keine vorhandene .blend-Datei im Workspace."
    except PathOutsideWorkspace as e:
        return None, None, None, str(e)
    return script, blend, code, None


async def _run(argv: list[str], cwd: Path, timeout: int):
    wrapped = " ".join(shlex.quote(a) for a in argv)
    env = sandbox.sandbox_env({"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"})
    return await DevLauncher().run(wrapped, cwd=cwd, timeout=timeout, env=env)


async def _execute(args: dict, ctx: ToolContext) -> ToolResult:
    if not is_installed():
        return ToolResult.fail("Blender ist nicht installiert. Ein Admin kann es im System-Fenster unter "
                               "Erweiterungen („3D / Blender“) einschalten.")
    if not sandbox.available():
        return ToolResult.fail(sandbox.UNAVAILABLE)
    script, blend, code, err = _resolve_inputs(args, ctx)
    if err:
        return ToolResult.fail(err)
    device = args.get("device", "gpu")
    if device not in ("gpu", "cpu"):
        return ToolResult.fail("`device` ist gpu oder cpu.")
    try:
        timeout = max(1, min(int(args.get("timeout", DEFAULT_TIMEOUT)), MAX_TIMEOUT))
    except (TypeError, ValueError):
        return ToolResult.fail("`timeout` muss eine Zahl sein.")

    ws = Path(ctx.workspace).resolve()
    work = ws / WORK_DIR
    work.mkdir(parents=True, exist_ok=True)
    (work / "hh_blender.py").write_text(PRELUDE, encoding="utf-8")
    temp = None
    if code is not None:
        temp = script = work / f"run-{uuid.uuid4().hex[:12]}.py"
        temp.write_text(code, encoding="utf-8")
    try:
        argv = build_argv(ws, ws, blend, script, gpu=device == "gpu")
        if device == "gpu":
            try:
                async with gpu_lock.lease("blender", max_wait_s=QUEUE_WAIT_S, extra_busy=gpu_lock.comfyui_busy):
                    res = await _run(argv, ws, timeout)
            except gpu_lock.GpuBusy as e:
                return ToolResult.fail(f"Die GPU blieb {int(QUEUE_WAIT_S // 60)} Minuten belegt ({e}). "
                                       "Später erneut versuchen oder device=cpu nutzen.")
        else:
            res = await _run(argv, ws, timeout)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

    out = {"exit_code": res.exit_code, "stdout": _tail(res.stdout), "stderr": _tail(res.stderr)}
    if res.timed_out:
        return ToolResult(success=False, output=out, error=f"Timeout nach {timeout}s",
                          metadata={"exit_code": res.exit_code})
    if res.exit_code != 0:
        return ToolResult(success=False, output=out, error=f"Blender endete mit Code {res.exit_code}",
                          metadata={"exit_code": res.exit_code})
    return ToolResult.ok(out, exit_code=res.exit_code)


TOOL = Tool(name="blender_run", description=_DESCRIPTION, schema=_SCHEMA, execute=_execute, category="media")
