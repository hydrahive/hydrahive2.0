"""Review Welle 3, R1: Beim Herunterfahren werden alle MCP-Verbindungen geschlossen.

``api/lifespan.py`` ruft ``mcp.manager.disconnect_all()`` im Shutdown-Teil (nach ``yield``) auf, begrenzt durch einen
Timeout; Fehler werden geloggt, nicht geworfen.
"""
from __future__ import annotations

import ast
import asyncio
import inspect
import logging

import pytest

from hydrahive.api import lifespan as lifespan_mod
from hydrahive.mcp import manager as mcp_manager


def _run(coro):
    return asyncio.run(coro)


def test_disconnect_mcp_ruft_disconnect_all(monkeypatch):
    calls: list[str] = []

    async def fake_disconnect_all() -> None:
        calls.append("disconnect_all")

    monkeypatch.setattr(mcp_manager, "disconnect_all", fake_disconnect_all)
    _run(lifespan_mod._disconnect_mcp())
    assert calls == ["disconnect_all"]


def test_disconnect_mcp_schliesst_echte_clients(monkeypatch):
    """Ende-zu-Ende über den echten Manager: jeder Client im Pool bekommt close(), der Pool ist danach leer."""
    closed: list[str] = []

    class FakeClient:
        def __init__(self, sid: str) -> None:
            self.sid = sid
            self.is_connected = True

        async def close(self) -> None:
            closed.append(self.sid)

    monkeypatch.setattr(mcp_manager, "_clients", {"a": FakeClient("a"), "b": FakeClient("b")})
    _run(lifespan_mod._disconnect_mcp())
    assert sorted(closed) == ["a", "b"]
    assert mcp_manager._clients == {}


def test_disconnect_mcp_fehler_wird_geloggt_nicht_geworfen(monkeypatch, caplog):
    async def kaputt() -> None:
        raise RuntimeError("server weg")

    monkeypatch.setattr(mcp_manager, "disconnect_all", kaputt)
    with caplog.at_level(logging.ERROR, logger=lifespan_mod.logger.name):
        _run(lifespan_mod._disconnect_mcp())        # darf nicht werfen
    assert any("disconnect_all" in r.getMessage() for r in caplog.records)


def test_disconnect_mcp_timeout_blockiert_shutdown_nicht(monkeypatch, caplog):
    async def haengt() -> None:
        await asyncio.sleep(30)

    monkeypatch.setattr(mcp_manager, "disconnect_all", haengt)

    async def go() -> float:
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        await lifespan_mod._disconnect_mcp(timeout=0.05)
        return loop.time() - t0

    with caplog.at_level(logging.WARNING, logger=lifespan_mod.logger.name):
        dauer = _run(go())
    assert dauer < 2
    assert any("Timeout" in r.getMessage() for r in caplog.records)


def test_standard_timeout_ist_begrenzt():
    assert 0 < lifespan_mod.MCP_SHUTDOWN_TIMEOUT <= 15


def _lifespan_func() -> ast.AsyncFunctionDef:
    tree = ast.parse(inspect.getsource(lifespan_mod))
    funcs = [n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "lifespan"]
    assert len(funcs) == 1, "genau eine lifespan-Funktion erwartet"
    return funcs[0]


def test_lifespan_ruft_disconnect_im_shutdown_teil():
    """Der Aufruf steht im Shutdown-Teil: auf oberster Ebene von lifespan, nach dem ``yield``."""
    func = _lifespan_func()
    body = func.body
    yield_idx = next(i for i, st in enumerate(body)
                     if isinstance(st, ast.Expr) and isinstance(st.value, ast.Yield))
    after = body[yield_idx + 1:]

    def ruft_disconnect(st: ast.stmt) -> bool:
        return (isinstance(st, ast.Expr) and isinstance(st.value, ast.Await)
                and isinstance(st.value.value, ast.Call)
                and getattr(st.value.value.func, "id", None) == "_disconnect_mcp")

    assert any(ruft_disconnect(st) for st in after), "await _disconnect_mcp() fehlt nach dem yield"
    assert not any(ruft_disconnect(st) for st in body[:yield_idx]), "darf nicht im Startup-Teil stehen"


@pytest.mark.parametrize("name", ["handoff_tasks.shutdown", "stop_listener"])
def test_disconnect_kommt_nach_handoffs(name):
    """Handoffs dürfen bis zum Schluss MCP-Werkzeuge nutzen, also erst danach trennen."""
    src = inspect.getsource(lifespan_mod.lifespan)
    shutdown = src.split("\n    yield\n", 1)[1]
    assert shutdown.index(name) < shutdown.index("await _disconnect_mcp()")
