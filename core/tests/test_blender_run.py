"""Werkzeug blender_run: Eingaben, Sandbox-Aufruf, GPU-Warteschlange.

Der Sandbox-Aufruf wird als Argumentliste geprüft (reine Funktion). Ein echter Lauf mit echtem Blender steht in
``test_real_blender_*`` und läuft nur, wenn HH_TEST_BLENDER auf einen entpackten Blender zeigt.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from hydrahive.system import blender_status as bs
from hydrahive.system import gpu_lock
from hydrahive.tools import blender_run as br
from hydrahive.tools._launcher import LaunchResult
from hydrahive.tools.base import ToolContext


@pytest.fixture
def ctx(tmp_path: Path) -> ToolContext:
    ws = tmp_path / "ws"
    ws.mkdir()
    return ToolContext(session_id="s", agent_id="a", user_id="u", workspace=ws)


@pytest.fixture
def blender(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    exe = tmp_path / "blender" / "current" / "blender"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    monkeypatch.setattr(br, "is_installed", lambda: True)
    monkeypatch.setattr(br, "blender_exe", lambda: exe)
    monkeypatch.setattr(br.sandbox, "available", lambda: True)
    monkeypatch.setattr(gpu_lock, "_holder", None)
    return exe


@pytest.fixture
def runs(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    calls: list[dict] = []

    async def fake(argv, cwd, timeout):
        calls.append({"argv": argv, "timeout": timeout, "holder": gpu_lock.holder()})
        return LaunchResult(exit_code=0, stdout="ok", stderr="")

    monkeypatch.setattr(br, "_run", fake)

    async def free() -> bool:
        return False

    monkeypatch.setattr(gpu_lock, "comfyui_busy", free)
    return calls


def test_registered_in_media_category() -> None:
    from hydrahive.tools import REGISTRY
    assert REGISTRY["blender_run"].category == "media"


async def test_not_installed_says_so(ctx: ToolContext, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(br, "is_installed", lambda: False)
    r = await br._execute({"script": "print(1)"}, ctx)
    assert not r.success and "nicht installiert" in r.error


async def test_no_sandbox_means_no_execution(ctx: ToolContext, blender: Path, runs, monkeypatch) -> None:
    monkeypatch.setattr(br.sandbox, "available", lambda: False)
    r = await br._execute({"script": "print(1)"}, ctx)
    assert not r.success and runs == []                     # fail-closed: nie ungeschützt


@pytest.mark.parametrize("args", [
    {}, {"script": "x", "script_path": "a.py"}, {"script": "x" * (br.MAX_SCRIPT_CHARS + 1)},
    {"script": "x", "device": "tpu"}, {"script": "x", "timeout": "abc"},
])
async def test_bad_input_is_rejected(ctx: ToolContext, blender: Path, runs, args: dict) -> None:
    r = await br._execute(args, ctx)
    assert not r.success and runs == []


@pytest.mark.parametrize("path", ["../draussen.py", "/etc/passwd", "fehlt.py"])
async def test_script_path_must_be_inside_workspace(ctx: ToolContext, blender: Path, runs, path: str) -> None:
    r = await br._execute({"script_path": path}, ctx)
    assert not r.success and runs == []


async def test_blend_file_must_be_a_blend_inside_workspace(ctx: ToolContext, blender: Path, runs) -> None:
    (ctx.workspace / "a.txt").write_text("x")
    assert not (await br._execute({"script": "x", "blend_file": "a.txt"}, ctx)).success
    assert not (await br._execute({"script": "x", "blend_file": "../x.blend"}, ctx)).success
    assert runs == []


async def test_inline_script_is_written_run_and_removed(ctx: ToolContext, blender: Path, runs) -> None:
    r = await br._execute({"script": "print('hallo')", "device": "cpu"}, ctx)
    assert r.success and r.output["stdout"] == "ok"
    work = ctx.workspace / br.WORK_DIR
    assert (work / "hh_blender.py").is_file()
    assert list(work.glob("run-*.py")) == []                # Wegwerf-Skript aufgeräumt
    argv = runs[0]["argv"]
    assert str(work) in " ".join(argv) and argv[-2] == "--python" and argv[-1].endswith(".py")


async def test_argv_isolation(ctx: ToolContext, blender: Path, runs) -> None:
    await br._execute({"script": "x", "device": "cpu"}, ctx)
    argv = runs[0]["argv"]
    assert "--unshare-net" in argv                          # kein Netz
    i = argv.index("--ro-bind", argv.index("--unshare-net"))
    assert argv[i + 2] == br.SANDBOX_BLENDER                # Blender nur lesbar
    assert not any(a.startswith("/dev/nvidia") for a in argv)   # CPU: keine GPU-Geräte
    assert "-b" in argv and "--python-exit-code" in argv


async def test_gpu_passes_nvidia_devices_only_for_gpu(ctx: ToolContext, blender: Path, runs, monkeypatch) -> None:
    monkeypatch.setattr(br, "_nvidia_devices", lambda: ["/dev/nvidia0", "/dev/nvidiactl"])
    await br._execute({"script": "x", "device": "gpu"}, ctx)
    argv = runs[0]["argv"]
    for dev in ("/dev/nvidia0", "/dev/nvidiactl"):
        assert argv[argv.index(dev) - 1] == "--dev-bind"


async def test_gpu_run_holds_the_lock_cpu_does_not(ctx: ToolContext, blender: Path, runs) -> None:
    await br._execute({"script": "x", "device": "gpu"}, ctx)
    await br._execute({"script": "x", "device": "cpu"}, ctx)
    assert [c["holder"] for c in runs] == ["blender", None]
    assert gpu_lock.holder() is None


async def test_gpu_run_waits_for_comfyui(ctx: ToolContext, blender: Path, runs, monkeypatch) -> None:
    state = {"n": 0}

    async def busy() -> bool:
        state["n"] += 1
        return state["n"] < 3

    monkeypatch.setattr(gpu_lock, "comfyui_busy", busy)
    monkeypatch.setattr(gpu_lock, "POLL_S", 0.01)
    r = await br._execute({"script": "x", "device": "gpu"}, ctx)
    assert r.success and state["n"] >= 3


async def test_gpu_busy_too_long_fails_with_hint(ctx: ToolContext, blender: Path, runs, monkeypatch) -> None:
    async def always() -> bool:
        return True

    monkeypatch.setattr(gpu_lock, "comfyui_busy", always)
    monkeypatch.setattr(gpu_lock, "POLL_S", 0.01)
    monkeypatch.setattr(br, "QUEUE_WAIT_S", 0.05)
    r = await br._execute({"script": "x", "device": "gpu"}, ctx)
    assert not r.success and "device=cpu" in r.error and runs == []


async def test_failure_and_timeout_are_reported(ctx: ToolContext, blender: Path, monkeypatch) -> None:
    async def fail(argv, cwd, timeout):
        return LaunchResult(exit_code=1, stdout="", stderr="Traceback")

    async def slow(argv, cwd, timeout):
        return LaunchResult(exit_code=-9, stdout="", stderr="", timed_out=True)

    monkeypatch.setattr(br, "_run", fail)
    r = await br._execute({"script": "x", "device": "cpu"}, ctx)
    assert not r.success and "Code 1" in r.error and r.output["stderr"] == "Traceback"
    monkeypatch.setattr(br, "_run", slow)
    r = await br._execute({"script": "x", "device": "cpu", "timeout": 5}, ctx)
    assert not r.success and "Timeout" in r.error


async def test_timeout_is_capped(ctx: ToolContext, blender: Path, runs) -> None:
    await br._execute({"script": "x", "device": "cpu", "timeout": 999999}, ctx)
    assert runs[0]["timeout"] == br.MAX_TIMEOUT


def test_long_output_is_shortened() -> None:
    assert len(br._tail("a" * 100_000)) < br.TAIL_CHARS + 50 and br._tail("kurz") == "kurz"


# ------------------------------------------------------------ Echter Blender (optional)

REAL = os.environ.get("HH_TEST_BLENDER", "")
real = pytest.mark.skipif(not (REAL and Path(REAL, "blender").is_file() and os.access("/usr/bin/bwrap", os.X_OK)),
                          reason="HH_TEST_BLENDER nicht gesetzt oder bwrap fehlt")


@pytest.fixture
def real_blender(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(br, "is_installed", lambda: True)
    monkeypatch.setattr(br, "blender_exe", lambda: Path(REAL, "blender"))
    monkeypatch.setattr(gpu_lock, "_holder", None)

    async def free() -> bool:
        return False

    monkeypatch.setattr(gpu_lock, "comfyui_busy", free)


@real
async def test_real_blender_renders_on_cpu_and_writes_into_workspace(ctx: ToolContext, real_blender) -> None:
    script = ("import bpy, hh_blender\n"
              "s = bpy.context.scene\n"
              "print('DEVICE', hh_blender.use_gpu())\n"
              "s.cycles.device = 'CPU'; s.cycles.samples = 4\n"
              "s.render.resolution_x = 160; s.render.resolution_y = 90\n"
              "s.render.filepath = 'out.png'\n"
              "bpy.ops.render.render(write_still=True)\n"
              "print('FERTIG')\n")
    r = await br._execute({"script": script, "device": "cpu", "timeout": 240}, ctx)
    assert r.success, (r.error, r.output)
    assert "FERTIG" in r.output["stdout"]
    assert (ctx.workspace / "out.png").stat().st_size > 100


@real
async def test_real_blender_has_no_network_and_cannot_see_the_host(ctx: ToolContext, real_blender) -> None:
    script = ("import socket, os\n"
              "try:\n    socket.create_connection(('1.1.1.1', 53), timeout=3); print('NETZ_OFFEN')\n"
              "except OSError:\n    print('NETZ_ZU')\n"
              "print('HOME_SICHTBAR' if os.path.exists('/home') else 'HOME_WEG')\n"
              "print('DATA_SICHTBAR' if os.path.exists('/var/lib/hydrahive2') else 'DATA_WEG')\n")
    r = await br._execute({"script": script, "device": "cpu", "timeout": 120}, ctx)
    assert r.success, (r.error, r.output)
    assert "NETZ_ZU" in r.output["stdout"] and "NETZ_OFFEN" not in r.output["stdout"]
    assert "HOME_WEG" in r.output["stdout"] and "DATA_WEG" in r.output["stdout"]


@real
async def test_real_blender_script_error_gives_nonzero_exit(ctx: ToolContext, real_blender) -> None:
    r = await br._execute({"script": "raise RuntimeError('kaputt')", "device": "cpu", "timeout": 120}, ctx)
    assert not r.success and "kaputt" in (r.output["stdout"] + r.output["stderr"])
