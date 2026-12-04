"""AgentLink-Zustand: nicht installiert / getrennt / Fehler (Review 29.11.2026, Welle 1, F2 + F3).

Erkennung „eingerichtet“ für beide Plattformen:
  Linux: systemd-Drop-in mit HH_AGENTLINK_URL (installer/modules/75-agentlink.sh),
  macOS: keine Env, aber hydralink in HL_DIR (installer/modules-mac/75-agentlink.sh).
"""
from __future__ import annotations

import asyncio
import errno
import logging

import httpx
import pytest

from hydrahive.agentlink import _ws_listener, install_state


@pytest.fixture
def no_service(tmp_path, monkeypatch):
    """System ohne AgentLink: kein Drop-in, kein HL_DIR, keine explizite URL."""
    monkeypatch.setattr(install_state, "SYSTEMD_DROPIN", tmp_path / "etc" / "agentlink.conf")
    monkeypatch.setenv("HL_DIR", str(tmp_path / "opt-hydralink"))
    monkeypatch.setenv("HH_AGENTLINK_URL", "")
    monkeypatch.setattr("hydrahive.settings.overrides.get_overrides", lambda: {})
    return tmp_path


def _create_backend_marker(no_service):
    marker = no_service / "opt-hydralink" / "agentlink" / "backend" / "main.py"
    marker.parent.mkdir(parents=True)
    marker.touch()


def _refused() -> BaseException:
    """Wie httpx es bei abgewiesener Verbindung liefert: ConnectError ← ConnectionRefusedError."""
    try:
        try:
            raise ConnectionRefusedError(errno.ECONNREFUSED, "Connection refused")
        except ConnectionRefusedError as inner:
            raise httpx.ConnectError("All connection attempts failed") from inner
    except httpx.ConnectError as outer:
        return outer


# --- Erkennung „Dienst eingerichtet“ ---------------------------------------------------------------

def test_no_service_is_not_installed(no_service):
    assert install_state.service_installed() is False


def test_linux_systemd_dropin_counts_as_installed(no_service):
    dropin = install_state.SYSTEMD_DROPIN
    dropin.parent.mkdir(parents=True)
    dropin.write_text("[Service]\nEnvironment=HH_AGENTLINK_URL=http://127.0.0.1:9000\n")
    assert install_state.service_installed() is True


def test_gui_url_override_counts_as_installed(no_service, monkeypatch):
    monkeypatch.setattr(
        "hydrahive.settings.overrides.get_overrides",
        lambda: {"agentlink_url": "http://127.0.0.1:9000"},
    )
    assert install_state.service_installed() is True


def test_linux_env_from_dropin_counts_as_installed(no_service, monkeypatch):
    # Nach dem Neustart steht HH_AGENTLINK_URL aus dem Drop-in in der Umgebung des Dienstes.
    monkeypatch.setenv("HH_AGENTLINK_URL", "http://127.0.0.1:9000")
    assert install_state.service_installed() is True


def test_macos_backend_marker_without_url_counts_as_installed(no_service):
    _create_backend_marker(no_service)
    assert install_state.service_installed() is True


def test_hl_dir_default_is_opt_hydralink(monkeypatch):
    monkeypatch.delenv("HL_DIR", raising=False)
    assert str(install_state.hl_dir()) == "/opt/hydralink"


# --- Einordnung nach Tills Definition --------------------------------------------------------------

def test_empty_hl_dir_does_not_count_as_installed(no_service):
    (no_service / "opt-hydralink").mkdir()
    assert install_state.service_installed() is False


def test_directory_at_backend_marker_path_does_not_count_as_installed(no_service):
    (no_service / "opt-hydralink" / "agentlink" / "backend" / "main.py").mkdir(parents=True)
    assert install_state.service_installed() is False


def test_refused_with_empty_hl_dir_is_not_installed(no_service):
    (no_service / "opt-hydralink").mkdir()
    state = install_state.classify(connected=False, probe_error=_refused(), answered=False)
    assert state == install_state.NOT_INSTALLED


def test_refused_with_service_is_disconnected(no_service):
    _create_backend_marker(no_service)
    state = install_state.classify(connected=False, probe_error=_refused(), answered=False)
    assert state == install_state.DISCONNECTED


def test_timeout_with_service_is_disconnected(no_service):
    _create_backend_marker(no_service)
    state = install_state.classify(connected=False, probe_error=httpx.ConnectTimeout("t"), answered=False)
    assert state == install_state.DISCONNECTED


def test_other_failure_without_service_is_error(no_service):
    state = install_state.classify(connected=False, probe_error=httpx.ConnectTimeout("t"), answered=False)
    assert state == install_state.ERROR


def test_answer_without_200_is_error(no_service):
    _create_backend_marker(no_service)
    assert install_state.classify(connected=False, probe_error=None, answered=True) == install_state.ERROR


def test_connected_wins(no_service):
    assert install_state.classify(connected=True, probe_error=None, answered=True) == install_state.CONNECTED


def test_multiple_refused_addresses_are_refused():
    exc = OSError("Multiple exceptions: [Errno 111] Connect call failed ('::1', 9000), "
                  "[Errno 111] Connect call failed ('127.0.0.1', 9000)")
    assert install_state.is_connection_refused(exc) is True
    assert install_state.is_connection_refused(OSError("Multiple exceptions: [Errno 111] a, [Errno 113] b")) is False


# --- Status-Endpunkt -------------------------------------------------------------------------------

def test_status_route_reports_not_installed(client, auth_headers, no_service, monkeypatch):
    from hydrahive.settings import settings
    (no_service / "opt-hydralink").mkdir()
    # Port 9 (discard) ist lokal zu: echte abgewiesene Verbindung, kein Mock.
    monkeypatch.setattr(settings, "agentlink_url", "http://127.0.0.1:9", raising=False)
    data = client.get("/api/agentlink/status", headers=auth_headers).json()
    assert data["configured"] is True and data["connected"] is False
    assert data["state"] == "not_installed"


def test_status_route_reports_disconnected_on_macos_install(client, auth_headers, no_service, monkeypatch):
    from hydrahive.settings import settings
    _create_backend_marker(no_service)
    monkeypatch.setattr(settings, "agentlink_url", "http://127.0.0.1:9", raising=False)
    data = client.get("/api/agentlink/status", headers=auth_headers).json()
    assert data["state"] == "disconnected"


# --- F3: kein Warn-Spam bei „nicht installiert“ ----------------------------------------------------

async def _run_listener(monkeypatch, exc_factory, attempts: int) -> None:
    from hydrahive.settings import settings
    monkeypatch.setattr(settings, "agentlink_ws_url", "ws://127.0.0.1:9/ws", raising=False)
    stop = asyncio.Event()
    calls = {"n": 0}
    backoffs: list[float] = []

    def fake_connect(*_a, **_kw):
        calls["n"] += 1
        if calls["n"] >= attempts:
            stop.set()
        raise exc_factory()

    async def fake_wait_for(aw, timeout):
        backoffs.append(timeout)
        aw.close()
        if stop.is_set():
            return None
        raise asyncio.TimeoutError

    monkeypatch.setattr(_ws_listener.websockets, "connect", fake_connect)
    monkeypatch.setattr(_ws_listener.asyncio, "wait_for", fake_wait_for)

    async def on_event(_):
        return None

    await _ws_listener.listen_loop(on_event, stop)
    return backoffs


def _disconnect_records(caplog):
    return [r for r in caplog.records if r.name == _ws_listener.logger.name and "WS-Disconnect" in r.getMessage()]


async def test_not_installed_reconnect_logs_debug_after_three_warnings(no_service, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG, logger=_ws_listener.logger.name)
    backoffs = await _run_listener(monkeypatch, lambda: ConnectionRefusedError(errno.ECONNREFUSED, "refused"), 8)
    levels = [r.levelno for r in _disconnect_records(caplog)]
    assert len(levels) == 8
    assert levels[:3] == [logging.WARNING] * 3
    assert levels[3:] == [logging.DEBUG] * 5
    # Backoff bleibt: verdoppelt sich bis höchstens 60 s.
    assert backoffs == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0]


async def test_installed_reconnect_keeps_warning(no_service, monkeypatch, caplog):
    _create_backend_marker(no_service)
    caplog.set_level(logging.DEBUG, logger=_ws_listener.logger.name)
    await _run_listener(monkeypatch, lambda: ConnectionRefusedError(errno.ECONNREFUSED, "refused"), 6)
    assert [r.levelno for r in _disconnect_records(caplog)] == [logging.WARNING] * 6


async def test_other_errors_keep_warning_without_service(no_service, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG, logger=_ws_listener.logger.name)
    await _run_listener(monkeypatch, lambda: TimeoutError("timeout"), 5)
    assert [r.levelno for r in _disconnect_records(caplog)] == [logging.WARNING] * 5
