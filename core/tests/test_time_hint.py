"""80-%-Hinweis bei Hintergrund-Aufträgen (Task f17deedd, Teil B).

Kurze Frist (1 s), Startzeit zurückgesetzt: nach 0,8 s hängt der Runner EINMAL
einen Hinweis an das nächste Tool-Ergebnis. Der Hinweis wird gespeichert, der
System-Prompt bleibt in allen Aufrufen byte-gleich.
"""
from __future__ import annotations

import asyncio
import time

import pytest

from hydrahive.agents import config as agent_config
from hydrahive.db import init_db
from hydrahive.db import messages as messages_db
from hydrahive.db import sessions as sessions_db
from hydrahive.runner import _time_hint
from hydrahive.runner import runner as runner_mod
from hydrahive.runner._runner_iter import IterationResult

AGENT_ID = "test-agent-001"


def test_kein_hinweis_vor_80_prozent():
    _time_hint.open_window("s-early", 100, started=time.monotonic() - 10)
    assert _time_hint.take_hint("s-early") is None
    _time_hint.reset_for_test()


def test_hinweis_genau_einmal_ab_80_prozent():
    _time_hint.open_window("s-late", 10, started=time.monotonic() - 8.5)
    assert _time_hint.take_hint("s-late") == _time_hint.HINT_TEXT
    assert _time_hint.take_hint("s-late") is None
    _time_hint.reset_for_test()


def test_ohne_fenster_nichts():
    blocks = [{"type": "tool_result", "tool_use_id": "t", "content": "x"}]
    assert _time_hint.apply_to_blocks("kein-fenster", blocks) is False
    assert blocks[0]["content"] == "x"


def test_hinweis_haengt_am_letzten_ergebnis():
    _time_hint.open_window("s-blk", 10, started=time.monotonic() - 9)
    blocks = [{"type": "tool_result", "tool_use_id": "a", "content": "A"},
              {"type": "tool_result", "tool_use_id": "b", "content": "B"}]
    assert _time_hint.apply_to_blocks("s-blk", blocks) is True
    assert blocks[0]["content"] == "A"
    assert blocks[1]["content"].startswith("B") and _time_hint.HINT_TEXT in blocks[1]["content"]
    _time_hint.reset_for_test()


def test_runner_persistiert_hinweis_einmal_und_system_prompt_bleibt_gleich(setup_test_env, monkeypatch):
    init_db()
    # Nachbartests setzen max_iterations=1 am gemeinsamen Test-Agenten → hier explizit.
    agent_config.update(AGENT_ID, max_iterations=10, compact_threshold_pct=100, tools=["shell_exec"])
    sid = sessions_db.create(agent_id=AGENT_ID, user_id="admin", title="hint-test").id
    systems: list[tuple[str, str]] = []
    calls = {"n": 0}

    async def fake_stream(**kw):
        systems.append((kw["stable_system"], kw["volatile_system"]))
        calls["n"] += 1
        n = calls["n"]
        if n <= 2:
            blocks = [{"type": "tool_use", "id": f"toolu_{n}", "name": "shell_exec", "input": {"cmd": f"echo {n}"}}]
            stop = "tool_use"
        else:
            blocks = [{"type": "text", "text": "fertig"}]
            stop = "end_turn"
        yield IterationResult(blocks=blocks, stop_reason=stop, used_model=kw["primary_model"],
                              input_tokens=1, output_tokens=1, cache_creation_tokens=0, cache_read_tokens=0)

    async def fake_process(tool_uses, *, sink=None, **kw):
        blocks = [{"type": "tool_result", "tool_use_id": tu["id"], "content": "ok", "is_error": False}
                  for tu in tool_uses]
        yield blocks

    monkeypatch.setattr(runner_mod, "stream_llm_call", fake_stream)
    monkeypatch.setattr(runner_mod, "process_tool_uses", fake_process)
    monkeypatch.setattr(runner_mod, "should_compact", lambda *a, **k: False)

    async def go():
        # Frist 1 s, schon 0,9 s verbraucht → beim ersten Tool-Ergebnis fällig
        w = _time_hint.open_window(sid, 1.0, started=time.monotonic() - 0.9)
        try:
            async for _ in runner_mod.run(sid, "arbeite"):
                pass
        finally:
            _time_hint.close_window(sid, w)

    asyncio.run(go())

    results = [b for m in messages_db.list_for_session(sid) if m.role == "user" and isinstance(m.content, list)
               for b in m.content if isinstance(b, dict) and b.get("type") == "tool_result"]
    assert len(results) == 2
    assert _time_hint.HINT_TEXT in results[0]["content"]       # persistiert am ersten Ergebnis
    assert _time_hint.HINT_TEXT not in results[1]["content"]   # einmalig
    assert len(systems) == 3
    assert systems[0] == systems[1] == systems[2]               # System-Prompt unverändert
    assert all(_time_hint.HINT_TEXT not in s for pair in systems for s in pair)


# --- Verdrahtung im Handoff-Receiver (Review-Befunde 1 und 2 zu PR #865) -------------------------

@pytest.fixture(autouse=True)
def _sauber():
    _time_hint.reset_for_test()
    yield
    _time_hint.reset_for_test()


def _receiver(monkeypatch, fake_consume):
    from hydrahive.runner import handoff_receiver as hr
    from hydrahive.agentlink.protocol import State, TaskBlock

    async def fake_reply(*a, **k):
        return True
    monkeypatch.setattr(hr, "_post_reply", fake_reply)
    monkeypatch.setattr(hr, "_consume_run", fake_consume)
    monkeypatch.setattr(hr, "_post_pause", fake_reply)
    monkeypatch.setattr(hr.db_agent_handoffs, "update_status", lambda *a, **k: None)
    monkeypatch.setattr(hr, "record_delegation_result", lambda *a, **k: None)
    monkeypatch.setattr(hr, "_shorten", lambda raw, *a, **k: raw)
    state = State(id="st-th", agent_id="caller", task=TaskBlock(type="feature", description="x"))
    return hr, state


def test_receiver_oeffnet_fenster_mit_frist_und_raeumt_auf(monkeypatch):
    seen = {}

    async def fake_consume(sid, user_input, output_parts, *, origin=None):
        w = _time_hint._windows.get(sid)
        seen["timeout"] = w.timeout if w else None
        return None

    hr, state = _receiver(monkeypatch, fake_consume)
    asyncio.run(hr._run_and_reply(state, "sid-ok", "hdb", run_timeout=7, user_input="x"))
    assert seen["timeout"] == 7
    assert "sid-ok" not in _time_hint._windows


def test_receiver_raeumt_bei_timeout_auf(monkeypatch):
    async def fake_consume(sid, user_input, output_parts, *, origin=None):
        await asyncio.sleep(5)

    hr, state = _receiver(monkeypatch, fake_consume)
    asyncio.run(hr._run_and_reply(state, "sid-to", "hdb", run_timeout=0.2, user_input="x"))
    assert "sid-to" not in _time_hint._windows


def test_zweiter_lauf_auf_laufende_session_laesst_fenster_des_ersten_in_ruhe(monkeypatch):
    from hydrahive.runner.concurrency import SessionAlreadyRunning
    first = _time_hint.open_window("sid-dup", 100, started=time.monotonic() - 90)

    async def fake_consume(sid, user_input, output_parts, *, origin=None):
        raise SessionAlreadyRunning(sid)

    hr, state = _receiver(monkeypatch, fake_consume)
    asyncio.run(hr._run_and_reply(state, "sid-dup", "hdb", run_timeout=100, user_input="x"))
    assert _time_hint._windows.get("sid-dup") is first       # weder überschrieben noch geschlossen
    assert _time_hint.take_hint("sid-dup") == _time_hint.HINT_TEXT
