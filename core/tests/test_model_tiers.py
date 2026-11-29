"""Modellstufen im Erststart-Assistenten (Zieldokument erststart-modellstufen, S1–S3).

Eine Pflegestelle (llm/model_tiers.py), Anthropic/Codex aus agents/templates/_defaults._FAMILY, keine erfundenen IDs,
erste verfügbare Wahl gewinnt, Varianten (multi-agent, :batch, auto*, pareto-*) nie vorne.
"""
from __future__ import annotations

import pytest

from hydrahive.agents.templates._defaults import _FAMILY
from hydrahive.llm import catalog as catalog_mod
from hydrahive.llm import model_tiers
from hydrahive.llm._catalog_data import METADATA, STATIC_MODELS
from hydrahive.llm.catalog_recommend import chat_model_tiers, is_variant, rank_chat_models


def _m(mid, **kw):
    base = {"id": mid, "category": "chat", "tool_use": True, "context_window": 128_000, "unknown": False,
            "output_modalities": []}
    base.update(kw)
    return base


async def _fallback_entry(provider_id, monkeypatch):
    """Katalog-Eintrag ohne Netz: Live-Liste leer → STATIC_MODELS + METADATA (Ersatz-Katalog)."""
    async def leer(*_a, **_k):
        return []
    monkeypatch.setattr(catalog_mod, "_cached_fetch", leer)
    monkeypatch.setattr(catalog_mod, "_cached_fetch_codex", leer)
    provider = {"id": provider_id, "name": provider_id, "api_key": "k", "models": []}
    return (await catalog_mod.catalog_for_providers([provider]))[0]


# ── S1: eine Pflegestelle ───────────────────────────────────────────────────────────────────────────────────────────


def test_mindestens_die_sechs_anbieter_sind_gepflegt():
    for pid in ("anthropic", "openai-codex", "openai", "openrouter", "minimax", "deepseek"):
        assert set(model_tiers.TIERS[pid]) == {"recommended", "budget", "strong"}, pid


def test_anthropic_und_codex_nutzen_FAMILY_statt_kopie():
    """Dieselben Objekte wie in _defaults._FAMILY – Änderungen dort wirken hier mit."""
    assert model_tiers.TIERS["anthropic"]["recommended"] is _FAMILY["sonnet"]
    assert model_tiers.TIERS["anthropic"]["strong"] is _FAMILY["opus"]
    assert model_tiers.TIERS["openai-codex"]["recommended"] is _FAMILY["chatgpt"]


def test_keine_erfundene_modell_id():
    """Jede eingetragene ID steht in STATIC_MODELS, METADATA oder _FAMILY. Familien-Präfixe (…*) sind keine IDs."""
    known = set(METADATA) | {m for ms in STATIC_MODELS.values() for m in ms} | {m for ms in _FAMILY.values() for m in ms}
    for pid, tiers in model_tiers.TIERS.items():
        for name, entries in tiers.items():
            for entry in entries:
                if entry.endswith("*"):
                    assert entry.startswith(f"{pid}/"), (pid, name, entry)
                else:
                    assert entry in known, (pid, name, entry)


def test_nur_ein_ort_mit_stufen():
    """Die Route liest die Stufen über catalog_recommend aus model_tiers – keine zweite Liste."""
    import inspect

    from hydrahive.api.routes import llm_catalog
    src = inspect.getsource(llm_catalog.get_recommended)
    assert "chat_model_tiers" in src and "claude-" not in src and "gpt-" not in src


# ── S2/S3: Stufen auswählen ─────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_anthropic_sonnet_haiku_opus_mit_ersatz_katalog(monkeypatch):
    tiers = chat_model_tiers("anthropic", await _fallback_entry("anthropic", monkeypatch))
    assert tiers == {"recommended": "claude-sonnet-5", "budget": "claude-haiku-4-5", "strong": "claude-opus-5-5"}
    assert "sonnet" in tiers["recommended"] and "haiku" in tiers["budget"] and "opus" in tiers["strong"]


def test_verfuegbare_id_gewinnt_erste_wahl_fehlt_zweite():
    """claude-sonnet-5 fehlt → claude-sonnet-4-6 (zweite Wahl aus _FAMILY["sonnet"])."""
    entry = {"models": [_m("claude-opus-4-8"), _m("claude-sonnet-4-5"), _m("claude-sonnet-4-6"), _m("claude-haiku-4-5")]}
    tiers = chat_model_tiers("anthropic", entry)
    assert tiers["recommended"] == "claude-sonnet-4-6"
    assert tiers["strong"] == "claude-opus-4-8"


def test_openrouter_nie_multi_agent_batch_oder_auto():
    """Beobachtet im Browser: Empfehlung war openrouter/x-ai/grok-4.20-multi-agent (größtes Kontextfenster)."""
    entry = {"models": [
        _m("openrouter/x-ai/grok-4.20-multi-agent", context_window=2_000_000, unknown=True, tool_use=None),
        _m("openrouter/auto", context_window=2_000_000, unknown=True, tool_use=None),
        _m("openrouter/anthropic/claude-sonnet-4.6:batch", unknown=True, tool_use=None),
        _m("openrouter/x-ai/grok-4.20", context_window=2_000_000, unknown=True, tool_use=None),
        _m("openrouter/anthropic/claude-opus-4.7", unknown=True, tool_use=None),
        _m("openrouter/anthropic/claude-sonnet-4.6", unknown=True, tool_use=None),
        _m("openrouter/minimax/minimax-m3:free", unknown=True, tool_use=None),
    ]}
    tiers = chat_model_tiers("openrouter", entry)
    rec = tiers["recommended"]
    assert rec == "openrouter/anthropic/claude-sonnet-4.6"
    assert not any(v in rec for v in ("multi-agent", ":batch")) and not rec.rsplit("/", 1)[-1].startswith("auto")
    assert tiers == {"recommended": rec, "budget": "openrouter/minimax/minimax-m3:free",
                     "strong": "openrouter/anthropic/claude-opus-4.7"}
    ranked = rank_chat_models(entry)
    assert ranked[-3:] == ["openrouter/x-ai/grok-4.20-multi-agent", "openrouter/auto",
                           "openrouter/anthropic/claude-sonnet-4.6:batch"]


def test_openrouter_ohne_sonnet_faellt_nicht_auf_variante():
    entry = {"models": [_m("openrouter/x-ai/grok-4.20-multi-agent", unknown=True), _m("openrouter/auto", unknown=True),
                        _m("openrouter/x-ai/grok-4.20", unknown=True)]}
    assert chat_model_tiers("openrouter", entry)["recommended"] == "openrouter/x-ai/grok-4.20"


def test_anbieter_ohne_stufen_nur_recommended():
    """Kein Fehler, recommended = erstes gepflegtes Nicht-Varianten-Modell, budget/strong leer."""
    entry = {"models": [_m("nvidia_nim/x/auto-router"), _m("nvidia_nim/meta/llama-3.1-8b-instruct", unknown=True),
                        _m("nvidia_nim/meta/llama-3.3-70b-instruct", context_window=8_000),
                        _m("nvidia_nim/qwen/qwen3.5-397b-a17b", context_window=262_144)]}
    assert chat_model_tiers("nvidia", entry) == {
        "recommended": "nvidia_nim/meta/llama-3.3-70b-instruct", "budget": None, "strong": None}


def test_leerer_katalog_ohne_fehler():
    assert chat_model_tiers("anthropic", {"models": []}) == {"recommended": None, "budget": None, "strong": None}
    assert chat_model_tiers("unbekannt", {}) == {"recommended": None, "budget": None, "strong": None}


def test_varianten_erkennung():
    for mid in ("openrouter/x-ai/grok-4.20-multi-agent", "openrouter/auto", "openrouter/auto-beta", "x/foo:batch",
                "openrouter/pareto-code", "openrouter/free"):
        assert is_variant(mid), mid
    for mid in ("claude-sonnet-5", "openrouter/minimax/minimax-m3:free", "openrouter/anthropic/claude-sonnet-4.6",
                "openai-codex/gpt-5.6-terra", "deepseek/deepseek-flash"):
        assert not is_variant(mid), mid


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_id", sorted(STATIC_MODELS))
async def test_ersatz_katalog_stufen_stammen_aus_dem_katalog(provider_id, monkeypatch):
    """Jede gesetzte Stufe ist ein Modell aus dem Katalog; recommended ist nie die starke Stufe."""
    entry = await _fallback_entry(provider_id, monkeypatch)
    ids = {m["id"] for m in entry["models"]}
    tiers = chat_model_tiers(provider_id, entry)
    assert tiers["recommended"] in ids
    assert all(v in ids for v in tiers.values() if v)
    assert tiers["recommended"] != tiers["strong"]


@pytest.mark.asyncio
async def test_ersatz_katalog_stufen_je_anbieter(monkeypatch):
    """Belegt die Tabelle im PR (ohne Netz, STATIC_MODELS + METADATA)."""
    got = {pid: chat_model_tiers(pid, await _fallback_entry(pid, monkeypatch)) for pid in sorted(STATIC_MODELS)}
    assert got == {
        "anthropic": {"recommended": "claude-sonnet-5", "budget": "claude-haiku-4-5", "strong": "claude-opus-5-5"},
        "deepseek": {"recommended": "deepseek/deepseek-flash", "budget": None, "strong": "deepseek/deepseek-v4-pro"},
        "minimax": {"recommended": "MiniMax-M3.1-Flash", "budget": None, "strong": "MiniMax-M3"},
        "openai-codex": {"recommended": "openai-codex/gpt-5.6-terra", "budget": "openai-codex/gpt-5.4-mini",
                         "strong": None},
    }


def test_openai_nie_das_teuerste_vorausgewaehlt():
    """Nach _pricing._OPENAI ist gpt-5 das teuerste – es ist die starke Stufe, nicht die Vorauswahl."""
    entry = {"models": [_m(i) for i in ("openai/gpt-5", "openai/gpt-5-mini", "openai/gpt-4o", "openai/gpt-4o-mini")]}
    assert chat_model_tiers("openai", entry) == {
        "recommended": "openai/gpt-5-mini", "budget": "openai/gpt-4o-mini", "strong": "openai/gpt-5"}
