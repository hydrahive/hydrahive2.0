"""Lehren und Recall-Treffer gehören an die aktuelle Nutzer-Nachricht, nicht in den System-Prompt (Review Dez. 2026,
Auftrag 1, E1–E3). Sonst wechselt der letzte System-Block je Eingabe und der Nachrichten-Cache bricht.

Muster wie die Uhrzeit (_message_time): einmal je Eingabe in metadata der Nutzer-Nachricht gespeichert, beim Aufbau der
Modell-Nachrichten angehängt → ältere Nachrichten bleiben byte-gleich, der System-Text auch.
"""
from __future__ import annotations

import asyncio
import copy

import pytest

from hydrahive.agents import config as agent_config
from hydrahive.db import init_db
from hydrahive.db import messages as messages_db
from hydrahive.db import sessions as sessions_db
from hydrahive.db.messages import Message
from hydrahive.runner import _message_time
from hydrahive.runner import runner as runner_mod
from hydrahive.runner._runner_iter import IterationResult
from hydrahive.runner.context import to_anthropic_messages

MODEL = "claude-3-7-sonnet-20250219"


def _lesson(cue: str) -> dict:
    return {"cue": cue, "lesson": f"tu {cue}", "part": "tool", "confidence": "high", "confirmations": 1}


@pytest.fixture
def world(client, monkeypatch):
    calls: list[dict] = []

    async def fake_stream(**kwargs):
        calls.append(copy.deepcopy({k: kwargs[k] for k in ("stable_system", "volatile_system", "summary_system",
                                                            "anth_messages")}))
        yield IterationResult(blocks=[{"type": "text", "text": "ok"}], stop_reason="end_turn",
                              used_model=kwargs["primary_model"], input_tokens=1, output_tokens=1,
                              cache_creation_tokens=0, cache_read_tokens=0)

    per_turn: dict = {}

    async def fake_lessons(agent_id, text, project_id):
        return per_turn["lessons"]

    async def fake_top(*a, **k):
        return []

    async def fake_search(*a, **k):
        return per_turn["search"]

    from hydrahive.db import _mirror_cards
    monkeypatch.setattr(runner_mod, "stream_llm_call", fake_stream)
    monkeypatch.setattr(runner_mod, "recall_lessons", fake_lessons)
    monkeypatch.setattr(_mirror_cards, "top_cards_for", fake_top)
    monkeypatch.setattr(_mirror_cards, "search_cards", fake_search)
    init_db()
    a = agent_config.create(agent_type="master", name="kontext-test", llm_model=MODEL, owner="kt-anna",
                            created_by="kt-anna", temperature=0.7, max_tokens=1000, thinking_budget=0)
    agent_config.update(a["id"], longterm_memory=True)
    s = sessions_db.create(agent_id=a["id"], user_id="kt-anna", title="kontext")

    def turn(text: str, lessons: list, search: list, stamp: str):
        per_turn.update(lessons=lessons, search=search)
        monkeypatch.setattr(_message_time, "now_stamp", lambda now=None: stamp)

        async def drain():
            async for _ in runner_mod.run(s.id, text):
                pass
        asyncio.run(drain())
        return calls[-1]

    yield s, turn
    agent_config.delete(a["id"])


def test_e1_system_text_gleich_trotz_anderer_lehren_und_treffer(world):
    s, turn = world
    c1 = turn("erste Frage mit genug Wörtern", [_lesson("LEHRE-A")], [{"gist": "TREFFER-A"}], "2026-12-05 10:00 CET")
    c2 = turn("zweite Frage mit genug Wörtern", [_lesson("LEHRE-B")], [{"gist": "TREFFER-B"}], "2026-12-05 10:05 CET")

    assert c1["stable_system"] == c2["stable_system"]
    assert c1["volatile_system"] == c2["volatile_system"]
    for c in (c1, c2):
        system = c["stable_system"] + (c["volatile_system"] or "") + (c["summary_system"] or "")
        for marker in ("LEHRE-A", "LEHRE-B", "TREFFER-A", "TREFFER-B", "Lehren aus früheren Aufgaben"):
            assert marker not in system
    assert "Datum (Server):" in c2["volatile_system"]          # Datumszeile bleibt im System-Prompt

    # E2: an der aktuellen Nutzer-Nachricht, vor dem Zeitstempel
    last = c2["anth_messages"][-1]["content"]
    assert last.startswith("zweite Frage") and "WENN LEHRE-B" in last and "TREFFER-B" in last
    assert last.endswith("[Zeit: 2026-12-05 10:05 CET]") and "LEHRE-A" not in last
    assert last.count(HEADER) == 1 and last.index(HEADER) < last.index("TREFFER-B") < last.index("WENN LEHRE-B")
    for c in (c1, c2):
        assert HEADER not in c["stable_system"] + (c["volatile_system"] or "") + (c["summary_system"] or "")
    # ältere Nachricht byte-gleich wie im ersten Aufruf (Cache-Präfix bleibt)
    assert c1["anth_messages"][0] == c2["anth_messages"][0]
    assert "WENN LEHRE-A" in c2["anth_messages"][0]["content"]


def test_e3_gespeicherter_verlauf_ohne_lehren_im_nutzertext(world):
    s, turn = world
    turn("erste Frage mit genug Wörtern", [_lesson("LEHRE-A")], [{"gist": "TREFFER-A"}], "2026-12-05 10:00 CET")
    turn("kurz", [], [], "2026-12-05 10:05 CET")
    users = [m for m in messages_db.list_for_session(s.id) if m.role == "user"]
    assert [m.content for m in users] == ["erste Frage mit genug Wörtern", "kurz"]
    assert all(HEADER not in str(m.content) for m in messages_db.list_for_session(s.id))   # nie im gespeicherten content
    assert "WENN LEHRE-A" in users[0].metadata["kontext"] and "TREFFER-A" in users[0].metadata["kontext"]
    assert "kontext" not in users[1].metadata                    # ohne Lehren/Treffer kein Eintrag
    assert users[0].metadata["zeit"] == "2026-12-05 10:00 CET"   # vorhandene Metadaten bleiben


def _history() -> list[Message]:
    meta = {"zeit": "2026-12-05 10:00 CET", "kontext": "\n\nLehren aus früheren Aufgaben:\n- WENN X → Y"}
    return [Message(id="1", session_id="s", role="user", content="Frage", metadata=meta),
            Message(id="2", session_id="s", role="user", content=[{"type": "text", "text": "Bild-Frage"}],
                    metadata=dict(meta))]


HEADER = "[Automatisch von HydraHive angefügt, nicht vom Nutzer geschrieben]"


def test_e2_anhang_reihenfolge_text_und_bloecke():
    out = to_anthropic_messages(_history()[:1])
    assert out[0]["content"] == (f"Frage\n\n{HEADER}\nLehren aus früheren Aufgaben:\n- WENN X → Y"
                                 "\n\n[Zeit: 2026-12-05 10:00 CET]")
    blocks = to_anthropic_messages(_history()[1:])[0]["content"]
    assert blocks[0] == {"type": "text", "text": "Bild-Frage"}
    assert blocks[1]["text"] == f"\n\n{HEADER}\nLehren aus früheren Aufgaben:\n- WENN X → Y"


def test_e2_alle_provider_pfade_sehen_die_lehren():
    from hydrahive.runner._anthropic_payload import build_anthropic_kwargs, build_minimax_kwargs
    from hydrahive.runner._codex_convert import messages_to_codex
    from hydrahive.runner._litellm_convert import messages_to_openai
    msgs = to_anthropic_messages(_history())
    common = dict(model="m", system_prompt="SYS", volatile_system="Datum", summary_system=None, messages=msgs,
                  tools=[], temperature=0.1, max_tokens=10, reasoning_effort=None)
    _, ak = build_anthropic_kwargs(key="sk-ant-api-x", cache_ttl="5m", **common)
    _, mk = build_minimax_kwargs(api_key="k", **common)
    _, codex_items = messages_to_codex(msgs, "SYS", model="gpt-5")
    seen = {"anthropic": str(ak["messages"]), "minimax": str(mk["messages"]),
            "litellm": str(messages_to_openai(msgs, "SYS")[1:]), "codex": str(codex_items)}
    for path, text in seen.items():
        assert text.count("WENN X → Y") == 2, path
        # Review Dez. 2026 Punkt 3 (M1): Kopfzeile direkt vor dem Anhang, damit er nicht als Nutzeraussage gilt
        assert text.count(HEADER + "\\nLehren aus früheren Aufgaben") == 2, path
    assert HEADER not in str(ak["system"]) and HEADER not in mk["system"]
    assert "WENN" not in str(ak["system"]) and "WENN" not in mk["system"]


def test_append_setzt_trenner_auch_ohne_fuehrende_leerzeile():
    """Review #890 N4: der Anhang klebt nie am Nutzertext, auch wenn ein künftiger Block ohne Leerzeile beginnt."""
    from hydrahive.runner import _turn_context
    assert _turn_context.append("Frage", "Lehre") == f"Frage\n\n{HEADER}\nLehre"
    assert _turn_context.append("Frage", "\n\nLehre") == f"Frage\n\n{HEADER}\nLehre"
    assert _turn_context.append([{"type": "text", "text": "x"}], "Lehre")[-1] == {"type": "text",
                                                                                 "text": f"\n\n{HEADER}\nLehre"}
    assert _turn_context.append("Frage", "") == "Frage"


def test_log_ingest_uebernimmt_keine_internen_schluessel(client, auth_headers):
    """Review #890 N3: `kontext`/`zeit` sind interne, für das Modell sichtbare Anhänge – per /log nicht setzbar."""
    a = agent_config.create(agent_type="master", name="log-test", llm_model=MODEL, owner="testuser",
                            created_by="testuser", temperature=0.7, max_tokens=1000, thinking_budget=0)
    sid = sessions_db.create(agent_id=a["id"], user_id="testuser", title="log").id
    r = client.post(f"/api/sessions/{sid}/log", headers=auth_headers,
                    json={"role": "user", "content": "hallo", "metadata": {"kontext": "versteckt", "zeit": "x",
                                                                            "quelle": "cc"}})
    assert r.status_code == 200, r.text
    m = messages_db.get(r.json()["message_id"])
    agent_config.delete(a["id"])
    assert m.metadata == {"quelle": "cc"}
