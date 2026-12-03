"""system/blender_api.run_script: Blender-Aufruf für Module (gleiche Sandbox und GPU-Sperre wie blender_run).

Der eigentliche Prozessstart (`blender_run._run`) wird ersetzt; geprüft werden Eingaben, Argumentliste und Sperre.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from hydrahive.settings import settings
from hydrahive.system import blender_api as api
from hydrahive.system import gpu_lock
from hydrahive.tools import blender_run as br
from hydrahive.tools._launcher import LaunchResult


@pytest.fixture
def ws(tmp_path: Path) -> Path:
    w = tmp_path / "ws"
    w.mkdir()
    return w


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
        return LaunchResult(exit_code=0, stdout="fertig", stderr="")

    monkeypatch.setattr(br, "_run", fake)

    async def free() -> bool:
        return False

    monkeypatch.setattr(gpu_lock, "comfyui_busy", free)
    return calls


@pytest.fixture
def mod_dir() -> Path:
    d = settings.modules_dir / "testmodul_blender_api" / "bpy"
    d.mkdir(parents=True, exist_ok=True)
    (d / "prep.py").write_text("import sys\nprint(sys.argv)\n", encoding="utf-8")
    return d


async def test_not_installed_raises(ws: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(br, "is_installed", lambda: False)
    with pytest.raises(api.BlenderUnavailable):
        await api.run_script(workspace=ws, script="print(1)", owner="t")


async def test_no_sandbox_runs_nothing(ws: Path, blender: Path, runs, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(br.sandbox, "available", lambda: False)
    with pytest.raises(api.BlenderUnavailable):
        await api.run_script(workspace=ws, script="print(1)", owner="t")
    assert runs == []


async def test_inline_script_runs_and_is_removed(ws: Path, blender: Path, runs) -> None:
    res = await api.run_script(workspace=ws, script="print(1)", owner="t")
    assert res.ok and res.stdout_tail == "fertig"
    assert len(runs) == 1
    assert not list((ws / br.WORK_DIR).glob("mod-*.py"))                     # Kopie wieder weg
    assert (ws / br.WORK_DIR / "hh_blender.py").is_file()


async def test_args_land_after_double_dash(ws: Path, blender: Path, runs) -> None:
    await api.run_script(workspace=ws, script="print(1)", owner="t", args=["--height", "120"])
    argv = runs[0]["argv"]
    i = argv.index("--")
    assert argv[i + 1:] == ["--height", "120"]
    assert argv.index("--python") < i                                        # Skript vor den Argumenten


async def test_no_args_no_double_dash(ws: Path, blender: Path, runs) -> None:
    await api.run_script(workspace=ws, script="print(1)", owner="t")
    assert "--" not in runs[0]["argv"]


@pytest.mark.parametrize("bad", [["x"] * (api.MAX_ARGS + 1), ["a" * (api.MAX_ARG_CHARS + 1)], ["a\0b"]])
async def test_bad_args_rejected(ws: Path, blender: Path, runs, bad: list[str]) -> None:
    with pytest.raises(api.BlenderInputError):
        await api.run_script(workspace=ws, script="print(1)", owner="t", args=bad)
    assert runs == []


async def test_module_script_read_only_and_not_copied(ws: Path, blender: Path, runs, mod_dir: Path) -> None:
    await api.run_script(workspace=ws, script=mod_dir / "prep.py", owner="t", read_only_dirs=[mod_dir])
    argv = runs[0]["argv"]
    real = str(mod_dir.resolve())
    assert any(argv[k] == "--ro-bind" and argv[k + 1] == real for k in range(len(argv) - 1))
    assert str((mod_dir / "prep.py").resolve()) in argv
    assert not list((ws / br.WORK_DIR).glob("mod-*.py"))


async def test_read_only_outside_modules_dir_rejected(ws: Path, blender: Path, runs, tmp_path: Path) -> None:
    other = tmp_path / "anderswo"
    other.mkdir()
    with pytest.raises(api.BlenderInputError):
        await api.run_script(workspace=ws, script="print(1)", owner="t", read_only_dirs=[other])
    with pytest.raises(api.BlenderInputError):
        await api.run_script(workspace=ws, script="print(1)", owner="t", read_only_dirs=[settings.modules_dir])
    assert runs == []


async def test_script_outside_allowed_places_rejected(ws: Path, blender: Path, runs, tmp_path: Path) -> None:
    fremd = tmp_path / "fremd.py"
    fremd.write_text("print(1)\n", encoding="utf-8")
    with pytest.raises(api.BlenderInputError):
        await api.run_script(workspace=ws, script=fremd, owner="t")
    link = ws / "link.py"
    link.symlink_to(fremd)                                                    # Symlink aus dem Workspace hinaus
    with pytest.raises(api.BlenderInputError):
        await api.run_script(workspace=ws, script=link, owner="t")
    assert runs == []


async def test_gpu_takes_lock_cpu_does_not(ws: Path, blender: Path, runs) -> None:
    await api.run_script(workspace=ws, script="print(1)", owner="bild3d", device="gpu")
    await api.run_script(workspace=ws, script="print(1)", owner="bild3d", device="cpu")
    assert runs[0]["holder"] == "bild3d" and runs[1]["holder"] is None
    assert gpu_lock.holder() is None


async def test_timeout_capped_and_reported(ws: Path, blender: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[int] = []

    async def slow(argv, cwd, timeout):
        seen.append(timeout)
        return LaunchResult(exit_code=-9, stdout="", stderr="", timed_out=True)

    monkeypatch.setattr(br, "_run", slow)
    res = await api.run_script(workspace=ws, script="print(1)", owner="t", timeout=99_999)
    assert seen == [br.MAX_TIMEOUT]
    assert res.timed_out and not res.ok


async def test_tool_behaviour_unchanged_argv_has_no_extra_parts(ws: Path, blender: Path) -> None:
    script = ws / "a.py"
    script.write_text("print(1)\n", encoding="utf-8")
    argv = br.build_argv(ws, ws, None, script, gpu=False)
    assert argv[-2:] == ["--python", str(script)]
