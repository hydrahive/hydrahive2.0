"""Tests für hydrahive.tools._browser_gpu (Task db95246e, Teil 1).

Alles gemockt — kein echter Browser, kein GPU-Zugriff nötig (im Projekt-
Container meldet nvidia-smi "Failed to initialize NVML", echte GPU-Tests
macht Till auf der .2, siehe _work/r1-gpu-notes.md).
"""
from __future__ import annotations

import json

import pytest

from hydrahive.tools import _browser_gpu as gpu
from hydrahive.tools import _browser_gpu_check as gpu_check


# --- mode() ---------------------------------------------------------------

def test_mode_default_off(monkeypatch):
    monkeypatch.delenv("HH_BROWSER_GPU", raising=False)
    assert gpu.mode() == "off"


@pytest.mark.parametrize("value", ["off", "auto", "on", "AUTO", "On"])
def test_mode_gueltige_werte(monkeypatch, value):
    monkeypatch.setenv("HH_BROWSER_GPU", value)
    assert gpu.mode() == value.lower()


def test_mode_unbekannter_wert_faellt_auf_off_zurueck(monkeypatch, caplog):
    monkeypatch.setenv("HH_BROWSER_GPU", "turbo")
    with caplog.at_level("WARNING"):
        assert gpu.mode() == "off"
    assert "turbo" in caplog.text


# --- gpu_available() -------------------------------------------------------

def test_gpu_available_per_device_pfad(tmp_path):
    dev = tmp_path / "nvidiactl"
    dev.write_text("x")
    assert gpu.gpu_available(env={"HH_NVIDIA_DEV": str(dev)}) is True


def test_gpu_available_ohne_device_und_ohne_nvidia_smi(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))  # kein nvidia-smi im PATH
    missing = tmp_path / "nicht-da"
    assert gpu.gpu_available(env={"HH_NVIDIA_DEV": str(missing), "PATH": str(tmp_path)}) is False


def test_gpu_available_per_nvidia_smi_attrappe(tmp_path):
    missing = tmp_path / "nicht-da"
    stub = tmp_path / "nvidia-smi"
    stub.write_text("#!/bin/bash\nexit 0\n")
    stub.chmod(0o755)
    env = {"HH_NVIDIA_DEV": str(missing), "PATH": str(tmp_path)}
    assert gpu.gpu_available(env=env) is True


def test_gpu_available_nvidia_smi_schlaegt_fehl(tmp_path):
    missing = tmp_path / "nicht-da"
    stub = tmp_path / "nvidia-smi"
    stub.write_text("#!/bin/bash\nexit 1\n")
    stub.chmod(0o755)
    env = {"HH_NVIDIA_DEV": str(missing), "PATH": str(tmp_path)}
    assert gpu.gpu_available(env=env) is False


# --- find_chrome() ---------------------------------------------------------

def _make_chrome(base, build):
    chrome_dir = base / ".cache" / "ms-playwright" / f"chromium-{build}" / "chrome-linux64"
    chrome_dir.mkdir(parents=True)
    chrome = chrome_dir / "chrome"
    chrome.write_text("#!/bin/bash\n")
    chrome.chmod(0o755)
    return chrome


def test_find_chrome_findet_binary(tmp_path):
    expected = _make_chrome(tmp_path, "1243")
    assert gpu.find_chrome(str(tmp_path)) == expected


def test_find_chrome_waehlt_neuestes_build(tmp_path):
    _make_chrome(tmp_path, "1100")
    neuestes = _make_chrome(tmp_path, "1243")
    assert gpu.find_chrome(str(tmp_path)) == neuestes


def test_find_chrome_ignoriert_headless_shell(tmp_path):
    hs_dir = tmp_path / ".cache" / "ms-playwright" / "chromium_headless_shell-1243" / "chrome-linux64"
    hs_dir.mkdir(parents=True)
    (hs_dir / "chrome").write_text("#!/bin/bash\n")
    (hs_dir / "chrome").chmod(0o755)
    assert gpu.find_chrome(str(tmp_path)) is None


def test_find_chrome_ohne_cache_dir(tmp_path):
    assert gpu.find_chrome(str(tmp_path / "leer")) is None


def test_find_chrome_nicht_ausfuehrbar_wird_ignoriert(tmp_path):
    chrome_dir = tmp_path / ".cache" / "ms-playwright" / "chromium-1243" / "chrome-linux64"
    chrome_dir.mkdir(parents=True)
    (chrome_dir / "chrome").write_text("nicht ausfuehrbar")
    assert gpu.find_chrome(str(tmp_path)) is None


# --- build_args() -----------------------------------------------------------

def test_build_args_enthaelt_alle_gpu_flags(tmp_path):
    args = gpu.build_args(str(tmp_path), 9333)
    for flag in gpu.GPU_FLAGS:
        assert flag in args
    assert "--remote-debugging-address=127.0.0.1" in args
    assert "--remote-debugging-port=9333" in args
    assert f"--user-data-dir={tmp_path / 'gpu-profile'}" in args
    assert args[-1] == "about:blank"


def test_build_args_bei_off_wird_gar_nicht_aufgerufen(tmp_path, monkeypatch):
    """Gegenprobe zu ensure_gpu_chromium: bei off keine Flags, kein Popen."""
    monkeypatch.delenv("HH_BROWSER_GPU", raising=False)

    def _popen_darf_nicht_laufen(*args, **kwargs):
        raise AssertionError("Popen darf bei HH_BROWSER_GPU=off nicht aufgerufen werden")

    result = gpu.ensure_gpu_chromium(str(tmp_path), popen=_popen_darf_nicht_laufen)
    assert result is None


# --- ensure_gpu_chromium() ---------------------------------------------------

def test_ensure_bei_off_liefert_none_ohne_prozessstart(tmp_path, monkeypatch):
    monkeypatch.setenv("HH_BROWSER_GPU", "off")
    calls = []

    def _popen(*args, **kwargs):
        calls.append(args)
        raise AssertionError("darf nicht aufgerufen werden")

    assert gpu.ensure_gpu_chromium(str(tmp_path), popen=_popen) is None
    assert calls == []


def test_ensure_auto_ohne_gpu_liefert_none(tmp_path, monkeypatch):
    monkeypatch.setenv("HH_BROWSER_GPU", "auto")
    result = gpu.ensure_gpu_chromium(
        str(tmp_path),
        gpu_check=lambda: False,
        chrome_finder=lambda dev_home: pytest.fail("darf nicht aufgerufen werden"),
        popen=lambda *a, **k: pytest.fail("darf nicht aufgerufen werden"),
    )
    assert result is None


def test_ensure_auto_ohne_chrome_binary_liefert_none(tmp_path, monkeypatch):
    monkeypatch.setenv("HH_BROWSER_GPU", "auto")
    result = gpu.ensure_gpu_chromium(
        str(tmp_path),
        gpu_check=lambda: True,
        chrome_finder=lambda dev_home: None,
        popen=lambda *a, **k: pytest.fail("darf nicht aufgerufen werden"),
    )
    assert result is None


class _FakeProc:
    def __init__(self, pid):
        self.pid = pid


def test_ensure_on_mit_gpu_startet_mit_build_args(tmp_path, monkeypatch):
    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    monkeypatch.setenv("HH_BROWSER_GPU_PORT", "9333")
    recorded = {}

    def _popen(cmd, **kwargs):
        recorded["cmd"] = cmd
        recorded["kwargs"] = kwargs
        return _FakeProc(pid=4242)

    result = gpu.ensure_gpu_chromium(
        str(tmp_path),
        gpu_check=lambda: True,
        chrome_finder=lambda dev_home: tmp_path / "chrome",
        popen=_popen,
        reachable=lambda port: True,
    )

    assert result == "http://127.0.0.1:9333"
    expected_args = gpu.build_args(str(tmp_path), 9333)
    assert recorded["cmd"] == [str(tmp_path / "chrome"), *expected_args]
    assert recorded["kwargs"]["start_new_session"] is True
    pid_file = tmp_path / "gpu-chromium.pid"
    assert pid_file.read_text(encoding="utf-8") == "4242"


def test_ensure_wiederverwendet_laufenden_prozess(tmp_path, monkeypatch):
    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    monkeypatch.setenv("HH_BROWSER_GPU_PORT", "9333")
    (tmp_path / "gpu-chromium.pid").write_text(str(_echter_laufender_pid()), encoding="utf-8")

    def _popen_darf_nicht_laufen(*args, **kwargs):
        raise AssertionError("bei laufendem Prozess darf nicht neu gestartet werden")

    result = gpu.ensure_gpu_chromium(
        str(tmp_path),
        popen=_popen_darf_nicht_laufen,
        reachable=lambda port: True,
    )
    assert result == "http://127.0.0.1:9333"


def _echter_laufender_pid() -> int:
    import os

    return os.getpid()


def test_ensure_timeout_wenn_nie_erreichbar(tmp_path, monkeypatch):
    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    monkeypatch.setenv("HH_BROWSER_GPU_PORT", "9333")
    # _POLL_INTERVAL_S/-TIMEOUT_S klein patchen, damit der Test nicht 10s wartet.
    monkeypatch.setattr(gpu, "_START_TIMEOUT_S", 0.3)
    monkeypatch.setattr(gpu, "_POLL_INTERVAL_S", 0.05)

    result = gpu.ensure_gpu_chromium(
        str(tmp_path),
        gpu_check=lambda: True,
        chrome_finder=lambda dev_home: tmp_path / "chrome",
        popen=lambda *a, **k: _FakeProc(pid=999999),
        reachable=lambda port: False,
    )
    assert result is None


# --- stop_gpu_chromium() -----------------------------------------------------

def test_stop_ohne_pid_datei_liefert_false(tmp_path):
    assert gpu.stop_gpu_chromium(str(tmp_path)) is False


# --- parse_renderer() --------------------------------------------------------

def test_parse_renderer_swiftshader_ist_software():
    stdout = json.dumps(
        {
            "renderer": (
                "ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), "
                "SwiftShader driver)"
            ),
            "vendor": "Google Inc. (Google)",
        }
    )
    result = gpu_check.parse_renderer(stdout)
    assert result["software"] is True
    assert "SwiftShader" in result["renderer"]


def test_parse_renderer_nvidia_ist_keine_software():
    stdout = json.dumps(
        {
            "renderer": "ANGLE (NVIDIA Corporation, NVIDIA GeForce RTX 3080/PCIe/SSE2, OpenGL 4.5.0)",
            "vendor": "Google Inc. (NVIDIA)",
        }
    )
    result = gpu_check.parse_renderer(stdout)
    assert result["software"] is False
    assert "NVIDIA" in result["renderer"]


def test_parse_renderer_ohne_webgl():
    stdout = json.dumps({"renderer": None, "vendor": None, "error": "kein WebGL"})
    result = gpu_check.parse_renderer(stdout)
    assert result["software"] is None
    assert result["error"] == "kein WebGL"


def test_parse_renderer_ohne_json_ausgabe():
    result = gpu_check.parse_renderer("irgendein Text ohne JSON")
    assert result["software"] is None
    assert "error" in result


def test_parse_renderer_llvmpipe_ist_software():
    stdout = json.dumps({"renderer": "llvmpipe (LLVM 15.0.0, 256 bits)", "vendor": "Mesa"})
    result = gpu_check.parse_renderer(stdout)
    assert result["software"] is True
