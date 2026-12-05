"""ttft_ms: Zeit bis zum ersten text_delta im Stream (Review Dez. 2026, Auftrag 7).

Start = unmittelbar vor dem Modellaufruf. Ohne Text-Delta (nur Tool-Aufruf,
kein Stream) bleibt ttft_ms None. Der Lauf selbst ändert sich nicht.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import replace

from hydrahive.db import init_db
from hydrahive.db import llm_calls as llm_calls_db
from hydrahive.db import sessions as sessions_db
from hydrahive.runner import _runner_iter
from hydrahive.runner import runner as runner_mod
from hydrahive.runner._call import CallResult
from hydrahive.runner.events import MessageStart, TextDelta

AGENT_ID = "test-agent-001"

_KW = dict(
    primary_model="claude-sonnet-4-7-20250101", fallback_models=[],
    stable_system="s", volatile_system="", summary_system=None, cache_ttl="5m",
    anth_messages=[{"role": "user", "content": "hi"}], tool_schemas=[],
    temperature=0.7, max_tokens=100, reasoning_effort=None,
)


def _fake_call(items_before: list, *, delay: float = 0.02, text: bool = True):
    async def fake(**kwargs):
        yield MessageStart()
        await asyncio.sleep(delay)
        for it in items_before:
            yield it
        if text:
            yield TextDelta(text="Hal")
            await asyncio.sleep(delay)
            yield TextDelta(text="lo")
            blocks = [{"type": "text", "text": "Hallo"}]
            stop = "end_turn"
        else:
            blocks = [{"type": "tool_use", "id": "t1", "name": "x", "input": {}}]
            stop = "tool_use"
        yield CallResult(blocks=blocks, stop_reason=stop, input_tokens=3, output_tokens=2,
                         model=kwargs["models"][0])
    return fake


def _collect(monkeypatch, fake):
    monkeypatch.setattr(_runner_iter, "call_with_stream_or_fallback", fake)

    async def go():
        events = []
        t0 = time.monotonic()
        async for item in _runner_iter.stream_llm_call(**_KW):
            events.append(item)
        return events, (time.monotonic() - t0) * 1000
    return asyncio.run(go())


def test_ttft_ist_zahl_zwischen_null_und_gesamtdauer(monkeypatch):
    events, total_ms = _collect(monkeypatch, _fake_call([]))
    result = events[-1]
    assert isinstance(result, _runner_iter.IterationResult)
    assert isinstance(result.ttft_ms, int)
    assert 0 <= result.ttft_ms <= total_ms
    # Erstes Delta kam nach ~20 ms, Ende erst nach ~40 ms: es zählt das ERSTE Delta.
    assert result.ttft_ms >= 15
    assert result.ttft_ms < total_ms
    # Events laufen unverändert durch.
    assert [type(e).__name__ for e in events[:-1]] == ["MessageStart", "TextDelta", "TextDelta"]


def test_ohne_text_delta_bleibt_ttft_none(monkeypatch):
    events, _ = _collect(monkeypatch, _fake_call([], text=False))
    assert events[-1].ttft_ms is None


def test_leeres_text_delta_zaehlt_nicht(monkeypatch):
    events, _ = _collect(monkeypatch, _fake_call([TextDelta(text="")], text=False))
    assert events[-1].ttft_ms is None


def test_llm_calls_zeile_enthaelt_ttft(monkeypatch, setup_test_env):
    init_db()
    sid = sessions_db.create(agent_id=AGENT_ID, user_id="admin", title="ttft-test").id
    monkeypatch.setattr(_runner_iter, "call_with_stream_or_fallback", _fake_call([]))
    monkeypatch.setattr(runner_mod, "should_compact", lambda *a, **k: False)

    async def drain():
        return [ev async for ev in runner_mod.run(sid, "sag hallo")]
    events = asyncio.run(drain())
    assert any(getattr(e, "type", "") == "done" for e in events), events

    rows = llm_calls_db.for_session(sid)
    assert len(rows) == 1
    row = rows[0]
    assert "ttft_ms" in row
    assert isinstance(row["ttft_ms"], int)
    assert 0 <= row["ttft_ms"] <= row["total_ms"]


def test_llm_calls_zeile_ohne_text_hat_ttft_none(monkeypatch, setup_test_env):
    init_db()
    sid = sessions_db.create(agent_id=AGENT_ID, user_id="admin", title="ttft-none").id

    async def only_tool_then_text(**kwargs):
        only_tool_then_text.n += 1
        if only_tool_then_text.n == 1:
            async for it in _fake_call([], text=False)(**kwargs):
                yield it
        else:
            async for it in _fake_call([])(**kwargs):
                yield it
    only_tool_then_text.n = 0

    async def fake_process(tool_uses, *, ctx, parent_message_id, sink=None, **kw):
        yield [{"type": "tool_result", "tool_use_id": "t1", "content": "ok", "is_error": False}]

    monkeypatch.setattr(_runner_iter, "call_with_stream_or_fallback", only_tool_then_text)
    monkeypatch.setattr(runner_mod, "process_tool_uses", fake_process)
    # Der gemeinsame Test-Agent kann aus anderen Tests max_iterations=1 tragen; hier braucht es zwei Runden.
    _orig_settings = runner_mod.run_settings
    monkeypatch.setattr(runner_mod, "run_settings",
                        lambda agent, **kw: replace(_orig_settings(agent, **kw), max_iterations=5))
    monkeypatch.setattr(runner_mod, "should_compact", lambda *a, **k: False)

    async def drain():
        return [ev async for ev in runner_mod.run(sid, "nimm ein Werkzeug")]
    asyncio.run(drain())

    rows = sorted(llm_calls_db.for_session(sid), key=lambda r: r["turn_in_session"])
    assert [r["turn_in_session"] for r in rows] == [1, 2]
    assert rows[0]["ttft_ms"] is None
    assert isinstance(rows[1]["ttft_ms"], int)
