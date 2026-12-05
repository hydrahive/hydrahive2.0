"""web_browser: Anbindung an das GPU-Chromium (Task db95246e, Teil 2a).

Alles gemockt — kein echter dev-browser, kein echter Browser, keine GPU.
_browser_gpu.ensure_gpu_chromium wird per monkeypatch ersetzt, der
tatsächliche Subprozess-Start (_run_dev_browser) wird wie in
test_web_browser_tool.py durch einen Fake ersetzt, der sich den Aufruf
merkt.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from hydrahive.tools import _browser_gpu
from hydrahive.tools import web_browser as wb
from hydrahive.tools.base import ToolContext


def _ctx() -> ToolContext:
    return ToolContext(session_id="s", agent_id="a", user_id="u", workspace=Path("/tmp"))


def _call(args):
    return asyncio.run(wb._execute(args, _ctx()))


@pytest.fixture
def recorder(monkeypatch, tmp_path):
    """Merkt sich jeden _run_dev_browser-Aufruf (Reihenfolge, cdp_url)."""
    calls = []
    state = {"result": (0, "ok\n", "")}

    async def run(script, env, timeout, cdp_url=None):
        calls.append(cdp_url)
        return state["result"]

    monkeypatch.setattr(wb, "_run_dev_browser", run)
    monkeypatch.setattr(wb.shutil, "which", lambda name: "/usr/bin/dev-browser")
    monkeypatch.setattr(wb.os.path, "expanduser", lambda p: str(tmp_path / "home"))
    return calls, state


# --- Default (HH_BROWSER_GPU unset/off): Verhalten byte-identisch zu vorher ---

def test_off_ruft_run_dev_browser_ohne_cdp_url_auf(recorder, monkeypatch):
    monkeypatch.delenv("HH_BROWSER_GPU", raising=False)
    calls, _ = recorder

    def _ensure_darf_nicht_laufen(dev_home):
        raise AssertionError("ensure_gpu_chromium darf bei off nicht aufgerufen werden")

    monkeypatch.setattr(_browser_gpu, "ensure_gpu_chromium", _ensure_darf_nicht_laufen)

    res = _call({"script": "console.log(1);"})

    assert res.success is True
    assert calls == [None]  # genau ein Aufruf, ohne cdp_url -> --headless


def test_off_explizit_gesetzt_verhaelt_sich_gleich(recorder, monkeypatch):
    monkeypatch.setenv("HH_BROWSER_GPU", "off")
    calls, _ = recorder
    monkeypatch.setattr(
        _browser_gpu,
        "ensure_gpu_chromium",
        lambda dev_home: pytest.fail("darf bei off nicht aufgerufen werden"),
    )

    _call({"script": "console.log(1);"})
    assert calls == [None]


# --- on mit gemocktem ensure_gpu_chromium: --connect statt --headless -------

def test_on_mit_gpu_chromium_nutzt_connect(recorder, monkeypatch):
    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    calls, _ = recorder
    monkeypatch.setattr(_browser_gpu, "ensure_gpu_chromium", lambda dev_home: "http://127.0.0.1:9333")

    res = _call({"script": "console.log(1);"})

    assert res.success is True
    assert calls == ["http://127.0.0.1:9333"]


def test_auto_ohne_gpu_faellt_auf_headless_zurueck(recorder, monkeypatch):
    monkeypatch.setenv("HH_BROWSER_GPU", "auto")
    calls, _ = recorder
    monkeypatch.setattr(_browser_gpu, "ensure_gpu_chromium", lambda dev_home: None)

    res = _call({"script": "console.log(1);"})

    assert res.success is True
    assert calls == [None]


# --- --connect schlägt fehl: einmaliger Rückfall auf --headless -------------

def test_connect_fehlschlag_faellt_einmal_auf_headless_zurueck(monkeypatch, tmp_path, caplog):
    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    monkeypatch.setattr(_browser_gpu, "ensure_gpu_chromium", lambda dev_home: "http://127.0.0.1:9333")
    monkeypatch.setattr(wb.shutil, "which", lambda name: "/usr/bin/dev-browser")
    monkeypatch.setattr(wb.os.path, "expanduser", lambda p: str(tmp_path / "home"))

    calls = []

    async def run(script, env, timeout, cdp_url=None):
        calls.append(cdp_url)
        if cdp_url:
            return (1, "", "Error: connect ECONNREFUSED 127.0.0.1:9333")
        return (0, "ok\n", "")

    monkeypatch.setattr(wb, "_run_dev_browser", run)

    with caplog.at_level("WARNING"):
        res = _call({"script": "console.log(1);"})

    assert res.success is True
    assert calls == ["http://127.0.0.1:9333", None]  # erst --connect, dann Rückfall
    assert "Rückfall auf --headless" in caplog.text


def test_connect_fehlschlag_ohne_passende_signatur_kein_rueckfall(monkeypatch, tmp_path):
    """Gegenprobe: ein anderer Fehler (z.B. Skriptfehler) löst keinen Rückfall aus."""
    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    monkeypatch.setattr(_browser_gpu, "ensure_gpu_chromium", lambda dev_home: "http://127.0.0.1:9333")
    monkeypatch.setattr(wb.shutil, "which", lambda name: "/usr/bin/dev-browser")
    monkeypatch.setattr(wb.os.path, "expanduser", lambda p: str(tmp_path / "home"))

    calls = []

    async def run(script, env, timeout, cdp_url=None):
        calls.append(cdp_url)
        return (1, "", "SKRIPTFEHLER: ReferenceError: x is not defined")

    monkeypatch.setattr(wb, "_run_dev_browser", run)

    res = _call({"script": "console.log(x);"})

    assert res.success is False
    assert calls == ["http://127.0.0.1:9333"]  # kein zweiter Versuch


def test_seitenfehler_connection_refused_loest_keinen_rueckfall_aus(monkeypatch, tmp_path):
    """Review W1: ERR_CONNECTION_REFUSED der Zielseite ist kein CDP-Fehler – das Skript darf nicht doppelt laufen."""
    monkeypatch.setenv("HH_BROWSER_GPU", "on")
    monkeypatch.setattr(_browser_gpu, "ensure_gpu_chromium", lambda dev_home: "http://127.0.0.1:41555")
    monkeypatch.setattr(wb.shutil, "which", lambda name: "/usr/bin/dev-browser")
    monkeypatch.setattr(wb.os.path, "expanduser", lambda p: str(tmp_path / "home"))
    calls = []

    async def run(script, env, timeout, cdp_url=None):
        calls.append(cdp_url)
        return (1, "", "page.goto: net::ERR_CONNECTION_REFUSED at http://localhost:3000")

    monkeypatch.setattr(wb, "_run_dev_browser", run)
    res = _call({"script": "await page.goto('http://localhost:3000');"})
    assert res.success is False
    assert calls == ["http://127.0.0.1:41555"]


def test_dienst_stop_beendet_gpu_chromium(monkeypatch):
    """Review W6: das Chromium überlebt sonst jeden Dienst-Neustart (KillMode=process)."""
    from hydrahive.api import lifespan

    seen = []
    monkeypatch.setattr(_browser_gpu, "stop_gpu_chromium", lambda dev_home: seen.append(dev_home) or True)
    asyncio.run(lifespan._stop_gpu_browser())
    assert seen == [_browser_gpu.default_dev_home()]


def test_start_beendet_liegengebliebenes_chromium_nur_bei_off(monkeypatch):
    """Review N3: nach Absturz des Dienstes bleibt ein Chromium liegen; bei mode=off beim Start beenden."""
    from hydrahive.api import lifespan

    seen = []
    monkeypatch.setattr(_browser_gpu, "stop_gpu_chromium", lambda dev_home: seen.append(dev_home) or True)
    monkeypatch.setenv("HH_BROWSER_GPU", "auto")
    asyncio.run(lifespan._stop_orphan_gpu_browser())
    assert seen == []
    monkeypatch.setenv("HH_BROWSER_GPU", "off")
    asyncio.run(lifespan._stop_orphan_gpu_browser())
    assert len(seen) == 1


# --- _run_dev_browser selbst: korrekter Befehl -------------------------------

def test_run_dev_browser_ohne_cdp_url_startet_headless(monkeypatch):
    recorded = {}

    class _FakeProc:
        returncode = 0

        async def communicate(self, input=None):
            return b"ok\n", b""

    async def fake_exec(*args, **kwargs):
        recorded["args"] = args
        return _FakeProc()

    monkeypatch.setattr(wb.asyncio, "create_subprocess_exec", fake_exec)

    asyncio.run(wb._run_dev_browser("console.log(1);", {}, 10))

    assert recorded["args"][:3] == ("dev-browser", "--headless")


def test_run_dev_browser_mit_cdp_url_startet_connect(monkeypatch):
    recorded = {}

    class _FakeProc:
        returncode = 0

        async def communicate(self, input=None):
            return b"ok\n", b""

    async def fake_exec(*args, **kwargs):
        recorded["args"] = args
        return _FakeProc()

    monkeypatch.setattr(wb.asyncio, "create_subprocess_exec", fake_exec)

    asyncio.run(wb._run_dev_browser("console.log(1);", {}, 10, "http://127.0.0.1:9333"))

    assert recorded["args"][:4] == ("dev-browser", "--connect", "http://127.0.0.1:9333")


# --- Stale-Daemon-Cleanup trifft nicht das GPU-Chromium ---------------------

def test_kill_stale_daemon_killt_nur_dev_browser_pid_nicht_gpu_chromium(tmp_path):
    """_kill_stale_daemon liest/killt nur .dev-browser/daemon.pid — eine
    separate gpu-chromium.pid (von _browser_gpu._pid_file, eigener Mechanismus)
    wird von dieser Funktion nicht einmal gelesen."""
    dev_home = tmp_path / "home"
    state_dir = dev_home / ".dev-browser"
    state_dir.mkdir(parents=True)
    (state_dir / "daemon.pid").write_text("999999", encoding="utf-8")  # garantiert tot

    gpu_pid_file = dev_home / "gpu-chromium.pid"
    gpu_pid_file.write_text(str(__import__("os").getpid()), encoding="utf-8")  # echter, laufender PID

    wb._kill_stale_daemon(str(dev_home))

    # gpu-chromium.pid wurde nicht gelöscht/angefasst — _kill_stale_daemon
    # kennt nur .dev-browser/daemon.{pid,sock}.
    assert gpu_pid_file.exists()
    assert gpu_pid_file.read_text(encoding="utf-8") == str(__import__("os").getpid())
