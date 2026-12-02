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
    def __init__(self, pid, alive=True):
        self.pid = pid
        self._alive = alive

    def poll(self):
        return None if self._alive else 1


def _fake_chrome(tmp_path, body="import time; time.sleep(120)"):
    """Echtes (harmloses) Chromium-Double: ein Python-Skript, das schläft; die Argumente stehen in /proc/<pid>/cmdline."""
    script = tmp_path / "fake-chrome"
    script.write_text(f"#!/usr/bin/env python3\n{body}\n")
    script.chmod(0o755)
    return script


def _alive(pid):
    import os

    try:
        os.waitpid(pid, os.WNOHANG)
        stat = open(f"/proc/{pid}/stat").read()
    except (OSError, ChildProcessError):
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def _wait_dead(pid, secs=5.0):
    import time

    end = time.monotonic() + secs
    while time.monotonic() < end:
        if not _alive(pid):
            return True
        time.sleep(0.05)
    return False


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
    # eigenes HOME/TMPDIR (ProtectHome macht das echte HOME read-only)
    assert recorded["kwargs"]["env"]["HOME"] == str(tmp_path)
    assert recorded["kwargs"]["env"]["TMPDIR"] == str(tmp_path / "tmp")
    pid_file = tmp_path / "gpu-chromium.pid"
    assert pid_file.read_text(encoding="utf-8") == "4242"


def test_standard_port_ist_zufaellig_und_kommt_aus_devtoolsactiveport(tmp_path, monkeypatch):
    """Kein fester, vorhersagbarer Port (Review F1/F2): --remote-debugging-port=0, echter Port aus dem 0700-Profil."""
    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    monkeypatch.delenv("HH_BROWSER_GPU_PORT", raising=False)
    assert "--remote-debugging-port=0" in gpu.build_args(str(tmp_path), gpu._port())

    def _popen(cmd, **kwargs):
        (tmp_path / "gpu-profile").mkdir(exist_ok=True)
        (tmp_path / "gpu-profile" / "DevToolsActivePort").write_text("41555\n/devtools/browser/x\n")
        return _FakeProc(pid=4242)

    seen = []
    result = gpu.ensure_gpu_chromium(
        str(tmp_path), gpu_check=lambda: True, chrome_finder=lambda d: tmp_path / "chrome", popen=_popen,
        reachable=lambda port: seen.append(port) or True,
    )
    assert result == "http://127.0.0.1:41555" and seen == [41555]
    assert oct((tmp_path / "gpu-profile").stat().st_mode & 0o777) == "0o700"


def test_pid_log_und_lock_nur_fuer_den_dienstnutzer(tmp_path, monkeypatch):
    """Review F4: UMask 0002 des Dienstes darf PID-Datei/Log nicht gruppenbeschreibbar machen."""
    import os

    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    monkeypatch.setenv("HH_BROWSER_GPU_PORT", "9333")
    old = os.umask(0o002)
    try:
        gpu.ensure_gpu_chromium(
            str(tmp_path), gpu_check=lambda: True, chrome_finder=lambda d: tmp_path / "chrome",
            popen=lambda *a, **k: _FakeProc(pid=4242), reachable=lambda port: True,
        )
    finally:
        os.umask(old)
    for name in ("gpu-chromium.pid", "gpu-chromium.log", "gpu-chromium.lock"):
        assert oct((tmp_path / name).stat().st_mode & 0o777) == "0o600", name


def test_no_sandbox_standard_und_abschaltbar(tmp_path, monkeypatch):
    monkeypatch.delenv("HH_BROWSER_GPU_SANDBOX", raising=False)
    assert "--no-sandbox" in gpu.build_args(str(tmp_path), 0)  # wie Playwright heute
    monkeypatch.setenv("HH_BROWSER_GPU_SANDBOX", "on")
    assert "--no-sandbox" not in gpu.build_args(str(tmp_path), 0)


def test_remote_debugging_nur_auf_loopback(tmp_path):
    args = gpu.build_args(str(tmp_path), 0)
    assert "--remote-debugging-address=127.0.0.1" in args
    assert not any(a.startswith("--remote-debugging-address=") and a != "--remote-debugging-address=127.0.0.1" for a in args)


def test_ensure_wiederverwendet_laufenden_eigenen_prozess(tmp_path, monkeypatch):
    import subprocess

    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    chrome = _fake_chrome(tmp_path)
    proc = subprocess.Popen([str(chrome), *gpu.build_args(str(tmp_path), 0)], start_new_session=True)
    try:
        (tmp_path / "gpu-chromium.pid").write_text(str(proc.pid), encoding="utf-8")
        (tmp_path / "gpu-profile").mkdir(exist_ok=True)
        (tmp_path / "gpu-profile" / "DevToolsActivePort").write_text("40001\n/x\n")

        def _popen_darf_nicht_laufen(*args, **kwargs):
            raise AssertionError("bei laufendem Prozess darf nicht neu gestartet werden")

        result = gpu.ensure_gpu_chromium(str(tmp_path), popen=_popen_darf_nicht_laufen, reachable=lambda port: True)
        assert result == "http://127.0.0.1:40001"
    finally:
        proc.kill()
        proc.wait()


def test_fremde_pid_in_pid_datei_wird_nie_signalisiert(tmp_path):
    """Review F4/W6: PID-Datei zeigt auf einen fremden Prozess (hier: der Test selbst) → kein Signal, nur Aufräumen."""
    import os

    (tmp_path / "gpu-chromium.pid").write_text(str(os.getpid()), encoding="utf-8")
    assert gpu.running_pid(str(tmp_path)) is None
    assert gpu.stop_gpu_chromium(str(tmp_path)) is False  # lebt noch → der Test läuft weiter
    assert not (tmp_path / "gpu-chromium.pid").exists()


def test_ensure_timeout_beendet_den_prozess_und_raeumt_auf(tmp_path, monkeypatch):
    """Review B2 (war rot): nach dem Start-Timeout lief das Chromium weiter, PID-Datei blieb stehen."""
    import subprocess

    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    monkeypatch.setattr(gpu, "_START_TIMEOUT_S", 0.4)
    monkeypatch.setattr(gpu, "_POLL_INTERVAL_S", 0.05)
    chrome = _fake_chrome(tmp_path)
    started = []

    def _popen(cmd, **kw):
        p = subprocess.Popen(cmd, **kw)
        started.append(p)
        return p

    result = gpu.ensure_gpu_chromium(
        str(tmp_path), gpu_check=lambda: True, chrome_finder=lambda d: chrome, popen=_popen, reachable=lambda port: False,
    )
    assert result is None
    assert _wait_dead(started[0].pid), "Prozess lief nach dem Timeout weiter (verwaist)"
    assert not (tmp_path / "gpu-chromium.pid").exists()


def test_ensure_sofort_beendetes_chromium_wartet_nicht_volle_zeit(tmp_path, monkeypatch):
    import subprocess
    import time

    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    chrome = _fake_chrome(tmp_path, body="raise SystemExit(3)")
    t0 = time.monotonic()
    result = gpu.ensure_gpu_chromium(
        str(tmp_path), gpu_check=lambda: True, chrome_finder=lambda d: chrome,
        popen=lambda cmd, **kw: subprocess.Popen(cmd, **kw), reachable=lambda port: False,
    )
    assert result is None and time.monotonic() - t0 < 5.0  # Standard-Timeout wäre 10 s


def test_haengendes_chromium_wird_vor_neustart_beendet(tmp_path, monkeypatch):
    """Review B2/W2: PID lebt, Port tot → altes beenden, dann genau ein neues (keine Stapelung)."""
    import subprocess

    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    monkeypatch.setattr(gpu, "_START_TIMEOUT_S", 0.3)
    monkeypatch.setattr(gpu, "_POLL_INTERVAL_S", 0.05)
    chrome = _fake_chrome(tmp_path)
    old = subprocess.Popen([str(chrome), *gpu.build_args(str(tmp_path), 0)], start_new_session=True)
    (tmp_path / "gpu-chromium.pid").write_text(str(old.pid), encoding="utf-8")
    started = []

    def _popen(cmd, **kw):
        p = subprocess.Popen(cmd, **kw)
        started.append(p)
        return p

    gpu.ensure_gpu_chromium(
        str(tmp_path), gpu_check=lambda: True, chrome_finder=lambda d: chrome, popen=_popen, reachable=lambda port: False,
    )
    assert old.wait(timeout=5) is not None
    assert len(started) == 1 and _wait_dead(started[0].pid)


def test_gleichzeitige_aufrufe_starten_nur_ein_chromium(tmp_path, monkeypatch):
    """Review W2: Dateisperre serialisiert prüfen→starten."""
    import subprocess
    import threading

    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    chrome = _fake_chrome(tmp_path)
    started = []

    def _popen(cmd, **kw):
        p = subprocess.Popen(cmd, **kw)
        started.append(p)
        (tmp_path / "gpu-profile").mkdir(exist_ok=True)
        (tmp_path / "gpu-profile" / "DevToolsActivePort").write_text("40002\n/x\n")
        return p

    results = []

    def _go():
        results.append(gpu.ensure_gpu_chromium(
            str(tmp_path), gpu_check=lambda: True, chrome_finder=lambda d: chrome, popen=_popen, reachable=lambda port: True,
        ))

    threads = [threading.Thread(target=_go) for _ in range(4)]
    [t.start() for t in threads]
    [t.join(timeout=20) for t in threads]
    try:
        assert len(started) == 1 and results == ["http://127.0.0.1:40002"] * 4
    finally:
        gpu.stop_gpu_chromium(str(tmp_path))


# --- stop_gpu_chromium() -----------------------------------------------------

def test_stop_ohne_pid_datei_liefert_false(tmp_path):
    assert gpu.stop_gpu_chromium(str(tmp_path)) is False


def test_stop_beendet_prozessgruppe_und_loescht_profil(tmp_path):
    """Review W6: Kindprozesse (Chromium startet viele) müssen mit; Profil mit Cookies wird gelöscht."""
    import subprocess
    import time

    child_pid_file = tmp_path / "child.pid"
    body = (
        "import os, subprocess, sys, time\n"
        f"c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
        f"open({str(child_pid_file)!r}, 'w').write(str(c.pid))\n"
        "time.sleep(120)"
    )
    chrome = _fake_chrome(tmp_path, body=body)
    proc = subprocess.Popen([str(chrome), *gpu.build_args(str(tmp_path), 0)], start_new_session=True)
    (tmp_path / "gpu-chromium.pid").write_text(str(proc.pid), encoding="utf-8")
    (tmp_path / "gpu-profile").mkdir(exist_ok=True)
    (tmp_path / "gpu-profile" / "Cookies").write_text("geheim")
    for _ in range(100):
        if child_pid_file.exists() and child_pid_file.read_text():
            break
        time.sleep(0.05)
    child = int(child_pid_file.read_text())

    assert gpu.stop_gpu_chromium(str(tmp_path)) is True
    proc.wait(timeout=5)
    assert _wait_dead(child), "Kindprozess überlebte das Beenden der Gruppe"
    assert not (tmp_path / "gpu-profile").exists() and not (tmp_path / "gpu-chromium.pid").exists()


def test_stop_wartet_auf_laufendes_ensure(tmp_path):
    """Review N1: Stop holt die Startsperre – ein gerade startendes ensure wird abgewartet."""
    import threading
    import time

    from hydrahive.tools import _browser_gpu_proc as proc

    order = []

    def _holder():
        with proc.start_lock(str(tmp_path)):
            order.append("ensure-start")
            time.sleep(0.4)
            order.append("ensure-ende")

    t = threading.Thread(target=_holder)
    t.start()
    time.sleep(0.1)
    gpu.stop_gpu_chromium(str(tmp_path))
    order.append("stop-fertig")
    t.join()
    assert order == ["ensure-start", "ensure-ende", "stop-fertig"]


def test_stop_haengt_nicht_ewig_an_der_sperre(tmp_path):
    """Herunterfahren darf nie an einer hängenden Sperre scheitern."""
    import time

    from hydrahive.tools import _browser_gpu_proc as proc

    t0 = time.monotonic()
    with proc.start_lock(str(tmp_path)):
        with proc.start_lock(str(tmp_path), wait_s=0.3):  # zweiter Halter, nicht rekursiv
            pass
    assert time.monotonic() - t0 < 2.0


def test_check_beendet_selbst_gestartetes_chromium(monkeypatch, tmp_path):
    """Review N2: --check mit erzwungenem auto darf kein Chromium offen lassen."""
    import subprocess

    monkeypatch.delenv("HH_BROWSER_GPU", raising=False)
    stopped = []
    monkeypatch.setattr(gpu_check, "ensure_gpu_chromium", lambda dev_home: "http://127.0.0.1:40009")
    monkeypatch.setattr(gpu_check, "stop_gpu_chromium", lambda dev_home: stopped.append(dev_home))
    monkeypatch.setattr(gpu_check, "_dev_home", lambda: str(tmp_path))
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="{}", stderr=""))
    gpu_check.main()
    assert stopped == [str(tmp_path)]


# --- connect_failed() --------------------------------------------------------

def test_connect_failed_nur_bei_cdp_endpunkt():
    url = "http://127.0.0.1:41555"
    assert gpu.connect_failed(url, "Error: connect ECONNREFUSED 127.0.0.1:41555") is True
    # Seitenfehler des Skripts → KEIN Rückfall (sonst läuft das Skript doppelt)
    assert gpu.connect_failed(url, "net::ERR_CONNECTION_REFUSED at http://localhost:3000") is False
    assert gpu.connect_failed(url, "") is False


# --- Diagnose (--check) --------------------------------------------------------

def test_check_setzt_auto_wenn_umgebung_nicht_geladen(monkeypatch):
    """Review B1: außerhalb von systemd ist HH_BROWSER_GPU nicht gesetzt → --check meldete immer 'off'."""
    import subprocess

    monkeypatch.delenv("HH_BROWSER_GPU", raising=False)
    seen = {}
    monkeypatch.setattr(gpu_check, "ensure_gpu_chromium", lambda dev_home: seen.setdefault("mode", gpu.mode()) and None)
    monkeypatch.setattr(gpu_check, "_dev_home", lambda: "/tmp")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="{}", stderr=""))
    gpu_check.main()
    assert seen["mode"] == "auto"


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
