"""A2: zentrale Media-Modell-Verwaltung (llm/media_models.py).

get_media_model(cat) liest llm.json:media_models[cat], Fallback = Default.
candidates(cat, katalog) filtert Live-Katalog-Einträge nach Output-/Input-
Modalität (image→output image, music/tts→output audio, transcribe→input audio).
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from hydrahive.llm import media_models as mm


# ---------------------------------------------------------------- get_media_model

def test_default_wenn_nicht_konfiguriert():
    assert mm.get_media_model("image", {}) == "openai/gpt-5-image-mini"
    assert mm.get_media_model("music", {}) == "google/lyria-3-pro-preview"
    # TTS-Default ist ein ECHTES Speech-Modell (/audio/speech), nicht gpt-audio (Konversation)
    assert mm.get_media_model("tts", {}) == "hexgrad/kokoro-82m"
    # vision = analyze_image-Default (#b321b967: google/gemini-2.5-flash wurde abgeschaltet)
    assert mm.get_media_model("vision", {}) == "google/gemini-4-hydrogen"


def test_config_wert_hat_vorrang():
    cfg = {"media_models": {"image": "google/gemini-3-pro-image-preview"}}
    assert mm.get_media_model("image", cfg) == "google/gemini-3-pro-image-preview"


def test_vision_config_wert_hat_vorrang():
    cfg = {"media_models": {"vision": "openai/gpt-4o"}}
    assert mm.get_media_model("vision", cfg) == "openai/gpt-4o"


def test_leerer_config_wert_faellt_auf_default():
    cfg = {"media_models": {"image": "  "}}
    assert mm.get_media_model("image", cfg) == "openai/gpt-5-image-mini"


def test_openrouter_prefix_wird_entfernt():
    """Katalog-IDs sind 'openrouter/…' — das Tool braucht den nackten Slug."""
    cfg = {"media_models": {"music": "openrouter/google/lyria-3-pro-preview"}}
    assert mm.get_media_model("music", cfg) == "google/lyria-3-pro-preview"


def test_unbekannte_kategorie_leer():
    assert mm.get_media_model("voodoo", {}) == ""


# ---------------------------------------------------------------- candidates

_CATALOG = [
    {"id": "openrouter/openai/gpt-5-image-mini",
     "output_modalities": ["image", "text"], "input_modalities": ["text", "image"]},
    {"id": "openrouter/google/lyria-3-pro-preview",
     "output_modalities": ["audio", "text"], "input_modalities": ["text"]},
    {"id": "openrouter/openai/gpt-audio",
     "output_modalities": ["audio", "text"], "input_modalities": ["text", "audio"]},
    {"id": "openrouter/anthropic/claude-sonnet-4-6",
     "output_modalities": ["text"], "input_modalities": ["text", "image"]},
]


def test_candidates_image_nur_output_image():
    ids = [e["id"] for e in mm.candidates("image", _CATALOG)]
    assert ids == ["openrouter/openai/gpt-5-image-mini"]


def test_candidates_music_nur_audio_output():
    # Musik = output:audio (Lyria). gpt-audio ist auch audio-output, das ist ok —
    # der Mensch waehlt. TTS laeuft NICHT ueber candidates (eigene Speech-Quelle).
    music = {e["id"] for e in mm.candidates("music", _CATALOG)}
    assert "openrouter/google/lyria-3-pro-preview" in music
    assert "openrouter/anthropic/claude-sonnet-4-6" not in music


def test_candidates_unbekannte_kategorie_leer():
    assert mm.candidates("voodoo", _CATALOG) == []


def test_candidates_vision_nur_input_image():
    # vision = input:image (Vision-Modelle fuer analyze_image, nicht nur Bild-Generatoren)
    ids = {e["id"] for e in mm.candidates("vision", _CATALOG)}
    assert "openrouter/openai/gpt-5-image-mini" in ids
    assert "openrouter/anthropic/claude-sonnet-4-6" in ids
    assert "openrouter/google/lyria-3-pro-preview" not in ids


# ---------------------------------------------------------------- Speech-Modelle (/audio/speech)

_SPEECH_RESPONSE = {
    "data": [
        {"id": "hexgrad/kokoro-82m", "supported_voices": ["af_bella", "am_adam"]},
        {"id": "openai/gpt-4o-mini-tts-2025-12-15", "supported_voices": ["alloy", "nova"]},
        {"id": "", "supported_voices": ["x"]},  # ohne id → ignoriert
    ]
}


def _speech_client():
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json = MagicMock(return_value=_SPEECH_RESPONSE)
    client = AsyncMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    client.get = AsyncMock(return_value=resp)
    return client


@pytest.mark.asyncio
async def test_list_speech_models_parst_id_und_voices():
    mm._speech_cache_clear()
    with (
        patch("hydrahive.llm.media_models.httpx.AsyncClient", return_value=_speech_client()),
        patch("hydrahive.llm.media_models.openrouter_key", return_value="sk-or-v1-test"),
    ):
        models = await mm.list_speech_models(force=True)
    by_id = {m["id"]: m for m in models}
    assert by_id["hexgrad/kokoro-82m"]["voices"] == ["af_bella", "am_adam"]
    assert "" not in by_id  # leere id raus


@pytest.mark.asyncio
async def test_list_speech_models_leer_ohne_key():
    mm._speech_cache_clear()
    with patch("hydrahive.llm.media_models.openrouter_key", return_value=""):
        assert await mm.list_speech_models(force=True) == []


@pytest.mark.asyncio
async def test_first_voice_und_voices_for():
    mm._speech_cache_clear()
    with (
        patch("hydrahive.llm.media_models.httpx.AsyncClient", return_value=_speech_client()),
        patch("hydrahive.llm.media_models.openrouter_key", return_value="sk-or-v1-test"),
    ):
        assert await mm.first_voice("hexgrad/kokoro-82m") == "af_bella"
        assert await mm.first_voice("unbekannt/modell") is None
        assert await mm.voices_for("hexgrad/kokoro-82m") == ["af_bella", "am_adam"]
        assert await mm.voices_for("unbekannt/modell") == []


# ---------------------------------------------------------------- Image-Modelle (/images/models)

_IMAGE_RESPONSE = {
    "data": [
        {"id": "openai/gpt-image-2", "name": "GPT Image 2"},
        {"id": "google/gemini-3.1-flash-lite-image"},  # ohne name → id als name
        {"id": "", "name": "leer"},  # ohne id → ignoriert
    ]
}


def _client_returning(payload):
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json = MagicMock(return_value=payload)
    client = AsyncMock()
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=False)
    client.get = AsyncMock(return_value=resp)
    return client


@pytest.mark.asyncio
async def test_list_image_models_parst():
    mm._image_cache_clear()
    with (
        patch("hydrahive.llm.media_models.httpx.AsyncClient", return_value=_client_returning(_IMAGE_RESPONSE)),
        patch("hydrahive.llm.media_models.openrouter_key", return_value="sk-or-v1-test"),
    ):
        models = await mm.list_image_models(force=True)
    by_id = {m["id"]: m for m in models}
    assert by_id["openai/gpt-image-2"]["name"] == "GPT Image 2"
    assert by_id["google/gemini-3.1-flash-lite-image"]["name"] == "google/gemini-3.1-flash-lite-image"
    assert "" not in by_id


@pytest.mark.asyncio
async def test_list_image_models_leer_ohne_key():
    mm._image_cache_clear()
    with patch("hydrahive.llm.media_models.openrouter_key", return_value=""):
        assert await mm.list_image_models(force=True) == []


# ---------------------------------------------------------------- Audio-Modelle (output_modalities=audio)

_AUDIO_RESPONSE = {
    "data": [
        {"id": "google/lyria-3-pro-preview", "name": "Lyria 3 Pro",
         "architecture": {"output_modalities": ["audio", "text"]}},
        {"id": "openai/gpt-audio", "architecture": {"output_modalities": ["audio"]}},
        {"id": "some/text-only", "architecture": {"output_modalities": ["text"]}},  # kein audio → raus
        {"id": "", "architecture": {"output_modalities": ["audio"]}},  # leere id → raus
    ]
}


@pytest.mark.asyncio
async def test_list_audio_models_nur_audio_output():
    mm._audio_cache_clear()
    with (
        patch("hydrahive.llm.media_models.httpx.AsyncClient", return_value=_client_returning(_AUDIO_RESPONSE)),
        patch("hydrahive.llm.media_models.openrouter_key", return_value="sk-or-v1-test"),
    ):
        models = await mm.list_audio_models(force=True)
    ids = {m["id"] for m in models}
    assert "google/lyria-3-pro-preview" in ids
    assert "openai/gpt-audio" in ids
    assert "some/text-only" not in ids
    assert "" not in ids


@pytest.mark.asyncio
async def test_list_audio_models_leer_ohne_key():
    mm._audio_cache_clear()
    with patch("hydrahive.llm.media_models.openrouter_key", return_value=""):
        assert await mm.list_audio_models(force=True) == []


# ---------------------------------------------------------------- Video-Modelle (/videos/models)

_VIDEO_RESPONSE = {
    "data": [
        {"id": "google/veo-3.1", "name": "Veo 3.1",
         "supported_durations": [4, 6, 8], "supported_aspect_ratios": ["16:9", "9:16"]},
        {"id": "minimax/hailuo-2.3"},  # ohne Metadaten → leere Listen
    ]
}


@pytest.mark.asyncio
async def test_list_video_models_traegt_durations_und_aspects():
    mm._video_cache_clear()
    with (
        patch("hydrahive.llm.media_models.httpx.AsyncClient", return_value=_client_returning(_VIDEO_RESPONSE)),
        patch("hydrahive.llm.media_models.openrouter_key", return_value="sk-or-v1-test"),
    ):
        models = await mm.list_video_models(force=True)
    by_id = {m["id"]: m for m in models}
    assert by_id["google/veo-3.1"]["durations"] == [4, 6, 8]
    assert by_id["google/veo-3.1"]["aspect_ratios"] == ["16:9", "9:16"]
    # ohne Metadaten → leere Listen (Client fällt auf Freitext/Defaults zurück)
    assert by_id["minimax/hailuo-2.3"]["durations"] == []
    assert by_id["minimax/hailuo-2.3"]["aspect_ratios"] == []
