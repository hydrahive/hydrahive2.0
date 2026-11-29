"""Erststart-Assistent E4 (docs/specs/erststart-assistent.md) und Modellstufen S1–S3: Empfehlung je Anbieter aus dem
Katalog, gepflegte Stufen statt Kontextfenster, Varianten nie vorne."""
from __future__ import annotations

import inspect
import json

import pytest

from hydrahive.llm import catalog as catalog_mod
from hydrahive.llm import catalog_recommend
from hydrahive.llm._catalog_data import STATIC_MODELS
from hydrahive.llm.catalog_recommend import rank_chat_models, recommend_chat_model
from hydrahive.settings import settings


def _m(mid, **kw):
    base = {"id": mid, "category": "chat", "tool_use": True, "context_window": 128_000, "unknown": False,
            "output_modalities": []}
    base.update(kw)
    return base


def test_kontextfenster_zaehlt_nicht_mehr():
    """S2: Ohne Stufen gewinnt das erste gepflegte Modell, nicht das mit dem größten Kontextfenster."""
    entry = {"models": [_m("klein", context_window=32_000), _m("gross", context_window=1_000_000)]}
    assert recommend_chat_model(entry) == "klein"
    assert rank_chat_models(entry) == ["klein", "gross"]


def test_gepflegt_vor_unbekannt_und_werkzeuge_vor_unklar():
    entry = {"models": [
        _m("unbekannt", unknown=True, context_window=2_000_000),
        _m("ohne-beleg", tool_use=None, context_window=1_000_000),
        _m("gepflegt", context_window=200_000),
    ]}
    assert rank_chat_models(entry) == ["gepflegt", "ohne-beleg", "unbekannt"]


def test_ungeeignete_modelle_fallen_weg():
    entry = {"models": [
        _m("embed", category="embed"),
        _m("keine-werkzeuge", tool_use=False),
        _m("nur-bild", output_modalities=["image"]),
        _m("text", output_modalities=["text"]),
    ]}
    assert rank_chat_models(entry) == ["text"]


def test_gleichstand_behaelt_katalog_reihenfolge():
    entry = {"models": [_m("erst"), _m("zweit")]}
    assert rank_chat_models(entry) == ["erst", "zweit"]


def test_nichts_passendes_liefert_none():
    assert recommend_chat_model({"models": [_m("e", category="embed")]}) is None
    assert recommend_chat_model({"models": []}) is None


def test_keine_eigene_modellliste_neben_dem_katalog():
    """Die Rangfolge selbst kennt keine Modellnamen; gepflegt wird allein in llm/model_tiers.py."""
    src = inspect.getsource(catalog_recommend)
    for prefix in ("claude-", "gpt-", "MiniMax-", "gemini-", "deepseek"):
        assert f'"{prefix}' not in src, prefix


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_id", sorted(STATIC_MODELS))
async def test_jeder_anbieter_mit_ersatzliste_bekommt_eine_empfehlung(provider_id, monkeypatch):
    """Ohne Netz (Live-Liste leer) kommt die Empfehlung aus STATIC_MODELS + METADATA und ist ein Modell daraus."""
    async def leer(*_a, **_k):
        return []
    monkeypatch.setattr(catalog_mod, "_cached_fetch", leer)
    monkeypatch.setattr(catalog_mod, "_cached_fetch_codex", leer)
    provider = {"id": provider_id, "name": provider_id, "api_key": "k", "models": []}
    entry = (await catalog_mod.catalog_for_providers([provider]))[0]
    model = recommend_chat_model(entry)
    assert model in {m["id"] for m in entry["models"]}


@pytest.fixture
def _llm_json():
    path = settings.llm_config
    before = path.read_bytes() if path.exists() else None
    yield path
    if before is None:
        path.unlink(missing_ok=True)
    else:
        path.write_bytes(before)


def test_endpunkt_ohne_sonnet_empfiehlt_nicht_opus(client, admin_headers, _llm_json, monkeypatch):
    """Fehlt die gepflegte Vorauswahl im Katalog, wird das nächste passende Modell empfohlen – nie die starke Stufe."""
    _llm_json.write_text(json.dumps({"providers": [
        {"id": "anthropic", "name": "Anthropic", "api_key": "sk-ant-x", "models": []}], "default_model": ""}))

    async def live(_pid, _key):
        return [{"id": "claude-opus-4-8", "context_window": 1_000_000},
                {"id": "claude-haiku-4-5", "context_window": 200_000},
                {"id": "text-embedding-x", "context_window": 8_000}]
    monkeypatch.setattr(catalog_mod, "_cached_fetch", live)
    r = client.get("/api/llm/catalog/recommended", params={"provider_id": "anthropic"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["model"] == body["tiers"]["recommended"] == "claude-haiku-4-5"
    assert body["tiers"]["strong"] == "claude-opus-4-8"
    assert body["tiers"]["budget"] is None          # gleiche ID wie recommended → keine doppelte Karte
    assert body["candidates"] == ["claude-opus-4-8", "claude-haiku-4-5"]


def test_endpunkt_liefert_stufen(client, admin_headers, _llm_json, monkeypatch):
    """S2: tiers im Antwortformat, model = tiers.recommended, Sonnet statt Opus vorausgewählt."""
    _llm_json.write_text(json.dumps({"providers": [
        {"id": "anthropic", "name": "Anthropic", "api_key": "sk-ant-x", "models": []}], "default_model": ""}))

    async def live(_pid, _key):
        return [{"id": "claude-opus-4-8", "context_window": 1_000_000},
                {"id": "claude-sonnet-4-6", "context_window": 1_000_000},
                {"id": "claude-haiku-4-5", "context_window": 200_000},
                {"id": "text-embedding-x", "context_window": 8_000}]
    monkeypatch.setattr(catalog_mod, "_cached_fetch", live)
    r = client.get("/api/llm/catalog/recommended", params={"provider_id": "anthropic"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json() == {
        "provider_id": "anthropic", "model": "claude-sonnet-4-6",
        "tiers": {"recommended": "claude-sonnet-4-6", "budget": "claude-haiku-4-5", "strong": "claude-opus-4-8"},
        "candidates": ["claude-opus-4-8", "claude-sonnet-4-6", "claude-haiku-4-5"],
    }


def test_endpunkt_unbekannter_anbieter_404(client, admin_headers, _llm_json):
    _llm_json.write_text(json.dumps({"providers": [], "default_model": ""}))
    r = client.get("/api/llm/catalog/recommended", params={"provider_id": "nope"}, headers=admin_headers)
    assert r.status_code == 404 and r.json()["detail"]["code"] == "llm_provider_not_configured"


def test_endpunkt_nur_fuer_admins(client, auth_headers):
    r = client.get("/api/llm/catalog/recommended", params={"provider_id": "anthropic"}, headers=auth_headers)
    assert r.status_code == 403
