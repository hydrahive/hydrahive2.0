"""Uhrzeit pro Nachricht (Task a06f3522): Anhang an der neuen User-Nachricht, System-Prompt bleibt byte-gleich."""
from __future__ import annotations

import asyncio
import copy
from datetime import datetime, timezone

import pytest

from hydrahive.agents import config as agent_config
from hydrahive.db import init_db
from hydrahive.db import messages as messages_db
from hydrahive.db import sessions as sessions_db
from hydrahive.runner import _message_time
from hydrahive.runner import runner as runner_mod
from hydrahive.runner._runner_iter import IterationResult
from hydrahive.runner.context import to_anthropic_messages

MODEL = "claude-3-7-sonnet-20250219"


def test_stamp_hat_datum_uhrzeit_zone():
    s = _message_time.now_stamp(datetime(2026, 12, 2, 14, 31, tzinfo=timezone.utc))
    assert s.startswith("2026-") and ":" in s and len(s.split()) == 3


def test_append_stamp_text_und_bloecke():
    assert _message_time.append_stamp("hi", "X") == "hi\n\n[Zeit: X]"
    blocks = [{"type": "text", "text": "hi"}]
    out = _message_time.append_stamp(blocks, "X")
    assert out == [*blocks, {"type": "text", "text": "\n\n[Zeit: X]"}]
    assert blocks == [{"type": "text", "text": "hi"}]   # Eingabe nicht verändert


@pytest.fixture
def world(client, monkeypatch):
    calls: list[dict] = []

    async def fake_stream(**kwargs):
        calls.append(copy.deepcopy({k: kwargs[k] for k in ("stable_system", "volatile_system", "anth_messages")}))
        yield IterationResult(blocks=[{"type": "text", "text": "ok"}], stop_reason="end_turn",
                              used_model=kwargs["primary_model"], input_tokens=1, output_tokens=1,
                              cache_creation_tokens=0, cache_read_tokens=0)

    monkeypatch.setattr(runner_mod, "stream_llm_call", fake_stream)
    init_db()
    a = agent_config.create(agent_type="master", name="zeit-test", llm_model=MODEL, owner="zt-anna",
                            created_by="zt-anna", temperature=0.7, max_tokens=1000, thinking_budget=0)
    s = sessions_db.create(agent_id=a["id"], user_id="zt-anna", title="zeit")

    def turn(text: str, stamp: str):
        monkeypatch.setattr(_message_time, "now_stamp", lambda now=None: stamp)

        async def drain():
            async for _ in runner_mod.run(s.id, text):
                pass
        asyncio.run(drain())
        return calls[-1]

    yield s, turn
    agent_config.delete(a["id"])


def test_system_prompt_ueber_zwei_turns_byte_gleich_und_anhang_an_neuer_nachricht(world):
    s, turn = world
    c1 = turn("erste Frage", "2026-12-02 14:31 CET")
    c2 = turn("zweite Frage", "2026-12-02 14:47 CET")

    # Cache: System-Prompt (stabil UND volatil) enthält keine Uhrzeit und ist byte-gleich
    assert c1["stable_system"] == c2["stable_system"]
    assert c1["volatile_system"] == c2["volatile_system"]
    for sysp in (c2["stable_system"], c2["volatile_system"]):
        assert "14:31" not in sysp and "14:47" not in sysp and "[Zeit:" not in sysp

    # neue Nachricht trägt den Anhang
    last = c2["anth_messages"][-1]
    assert last["role"] == "user"
    assert last["content"].endswith("[Zeit: 2026-12-02 14:47 CET]")
    assert last["content"].startswith("zweite Frage")

    # ältere Nachricht: unverändert gegenüber Turn 1 (gleiche Bytes, alter Stempel bleibt)
    assert c1["anth_messages"][0] == c2["anth_messages"][0]
    assert c2["anth_messages"][0]["content"].endswith("[Zeit: 2026-12-02 14:31 CET]")

    # Anzeige/DB: Text der Nachricht bleibt ohne Anhang
    users = [m for m in messages_db.list_for_session(s.id) if m.role == "user"]
    assert [m.content for m in users] == ["erste Frage", "zweite Frage"]


def test_nachricht_ohne_stempel_bleibt_unveraendert(world):
    s, _ = world
    m = messages_db.append(s.id, "user", "alt")
    assert to_anthropic_messages([m]) == [{"role": "user", "content": "alt"}]


def test_tool_ergebnis_bekommt_keinen_stempel():
    from hydrahive.db.messages import Message
    blocks = [{"type": "tool_result", "tool_use_id": "t1", "content": "x"}]
    m = Message(id="1", session_id="s", role="user", content=blocks, created_at="x", token_count=None, metadata={})
    assert to_anthropic_messages([m])[0]["content"] == blocks


def test_blockliste_im_openai_konverter_mit_trenner():
    """Befund Review #866: Konverter fügen Textblöcke ohne Trenner zusammen – der Anhang braucht seinen eigenen Umbruch."""
    from hydrahive.db.messages import Message
    from hydrahive.runner._litellm_convert import messages_to_openai
    m = Message(id="1", session_id="s", role="user", content=[{"type": "text", "text": "Hallo"}],
                created_at="x", token_count=None, metadata={"zeit": "2026-12-02 14:31 CET"})
    out = messages_to_openai(to_anthropic_messages([m]))
    assert out[0]["content"] == "Hallo\n\n[Zeit: 2026-12-02 14:31 CET]"
