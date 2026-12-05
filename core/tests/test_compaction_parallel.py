"""Compaction-Stücke werden parallel zusammengefasst (Review Dezember 2026, Auftrag 6).

Die Stücke sind unabhängig: jedes bekommt nur seinen eigenen Text, nur das erste zusätzlich die bisherige
Zusammenfassung und die Fakten. Kein Stück liest die Ausgabe eines anderen; zusammengeführt wird erst danach.
"""
from __future__ import annotations

import asyncio

import pytest

from hydrahive.compaction import summarize as summ

MODEL = "claude-sonnet-4-6"


def _chunks(monkeypatch, n: int) -> list[str]:
    chunks = [f"[User]: stueck {i}" for i in range(n)]
    monkeypatch.setattr(summ, "estimate_dense_text", lambda text: 10**9 if text and "stueck" in text else 1)
    monkeypatch.setattr(summ, "split_at_message_boundaries", lambda _text, _limit: list(chunks))
    return chunks


def _run(previous: str | None = "ALT", facts: dict | None = None) -> str:
    return asyncio.run(summ._summarize_with(MODEL, "stueck-alles", previous, facts, 4096))


def test_stuecke_laufen_ueberlappend_hoechstens_drei_und_in_reihenfolge(monkeypatch):
    chunks = _chunks(monkeypatch, 7)
    state = {"now": 0, "max": 0}
    started: list[int] = []
    seen: dict[int, tuple[str | None, str]] = {}

    async def fake_single(model, system_prompt, history_text, previous_summary, facts_str, max_tokens):
        idx = chunks.index(history_text)
        started.append(idx)
        seen[idx] = (previous_summary, facts_str)
        state["now"] += 1
        state["max"] = max(state["max"], state["now"])
        # Spätere Stücke werden früher fertig: die Reihenfolge darf trotzdem nicht durcheinandergeraten.
        await asyncio.sleep(0.01 * (len(chunks) - idx))
        state["now"] -= 1
        return f"S{idx}"

    merged: list[list[str]] = []

    async def fake_merge(model, summaries, max_tokens, usable):
        merged.append(list(summaries))
        return "MERGED"

    monkeypatch.setattr(summ, "_single_summarize", fake_single)
    monkeypatch.setattr(summ, "_merge_summaries", fake_merge)

    assert _run(facts={"k": "v"}) == "MERGED"
    assert state["max"] == 3, "nicht überlappend oder mehr als 3 gleichzeitig"
    assert merged == [[f"S{i}" for i in range(7)]]
    assert sorted(started) == list(range(7))
    # Nur das erste Stück trägt die bisherige Zusammenfassung und die Fakten.
    assert seen[0][0] == "ALT" and seen[0][1]
    assert all(seen[i] == (None, "") for i in range(1, 7))


def test_fehler_in_einem_stueck_wirft_dieselbe_ausnahme_und_bricht_ab(monkeypatch):
    chunks = _chunks(monkeypatch, 6)
    calls: list[int] = []
    cancelled: list[int] = []

    async def fake_single(model, system_prompt, history_text, previous_summary, facts_str, max_tokens):
        idx = chunks.index(history_text)
        calls.append(idx)
        try:
            if idx == 1:
                await asyncio.sleep(0.01)
                raise RuntimeError("Error code: 429 rate_limit_error")
            await asyncio.sleep(1)
            return f"S{idx}"
        except asyncio.CancelledError:
            cancelled.append(idx)
            raise

    async def no_merge(*_a, **_k):
        raise AssertionError("Merge darf nach einem Fehler nicht laufen")

    monkeypatch.setattr(summ, "_single_summarize", fake_single)
    monkeypatch.setattr(summ, "_merge_summaries", no_merge)

    with pytest.raises(RuntimeError, match="429 rate_limit_error") as info:
        _run()
    assert type(info.value) is RuntimeError  # keine ExceptionGroup: Failover prüft die Ausnahme direkt
    # Laufende Stücke werden abgebrochen, wartende nie gestartet (kein unnötiges Bezahlen vor dem Failover).
    assert sorted(cancelled) == [0, 2]
    assert sorted(calls) == [0, 1, 2]


def test_bei_mehreren_fehlern_gewinnt_der_zuerst_aufgetretene(monkeypatch):
    chunks = _chunks(monkeypatch, 3)

    async def fake_single(model, system_prompt, history_text, previous_summary, facts_str, max_tokens):
        idx = chunks.index(history_text)
        await asyncio.sleep(0.01 if idx == 2 else 0.02)
        raise ValueError(f"fehler {idx}")

    monkeypatch.setattr(summ, "_single_summarize", fake_single)
    # Stück 2 scheitert zuerst; Stück 0 läuft dann schon und wird abgebrochen. Gemeldet wird der echte Fehler.
    with pytest.raises(ValueError, match="fehler 2"):
        _run()


def test_failover_greift_weiter_bei_fehler_in_einem_stueck(monkeypatch):
    chunks = _chunks(monkeypatch, 4)
    models: list[str] = []

    async def fake_single(model, system_prompt, history_text, previous_summary, facts_str, max_tokens):
        models.append(model)
        if model == MODEL and chunks.index(history_text) == 2:
            raise RuntimeError("Error code: 429 rate_limit_error")
        return f"{model}:{chunks.index(history_text)}"

    async def fake_merge(model, summaries, max_tokens, usable):
        return "|".join(summaries)

    monkeypatch.setattr(summ, "_single_summarize", fake_single)
    monkeypatch.setattr(summ, "_merge_summaries", fake_merge)
    monkeypatch.setattr(summ, "model_chain", lambda primary, fallbacks: [primary, "fallback-x"])

    result = asyncio.run(summ.summarize(model=MODEL, fallback_models=["fallback-x"], serialized_history="stueck-alles"))
    assert result == "|".join(f"fallback-x:{i}" for i in range(4))
