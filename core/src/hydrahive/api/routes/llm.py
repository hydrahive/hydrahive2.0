from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, status

from hydrahive.api.middleware.errors import coded
from pydantic import BaseModel, ConfigDict, Field, field_validator

from typing import Annotated

from hydrahive.api.middleware.auth import require_admin, require_auth
from hydrahive.llm import _config
from hydrahive.llm import client as llm_client
from hydrahive.llm import registry
from hydrahive.llm._codex_usage import fetch_usage as fetch_codex_usage
from hydrahive.llm._minimax_usage import fetch_usage as fetch_minimax_usage
from hydrahive.llm._oauth_usage import get_oauth_rate_limits
from hydrahive.llm._openrouter_credits import fetch_credits as fetch_openrouter_credits
from hydrahive.llm.model_ids import match_listed_id
from hydrahive.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/llm", tags=["llm"])


class LlmProvider(BaseModel):
    # extra="allow": OAuth-Block (oauth.access etc.) wird durchgereicht.
    # Ohne das würde model_dump() den OAuth-Block stillschweigend droppen.
    model_config = ConfigDict(extra="allow")
    id: str
    name: str
    api_key: str
    models: list[str]

    @field_validator("api_key")
    @classmethod
    def _strip_key(cls, v: str) -> str:
        # Beim Einfügen rutschen gern Leerzeichen/Zeilenumbrüche mit – im HTTP-Header sind sie verboten
        # (httpx: „Illegal header value“, im Chat nur „Connection error.“).
        return v.strip()


class LlmConfig(BaseModel):
    # extra="allow": media_backends (lokale ComfyUI/Switch-Backends) wird
    # durchgereicht, ohne dass model_dump() es stillschweigend droppt.
    model_config = ConfigDict(extra="allow")
    providers: list[LlmProvider] = []
    default_model: str = ""
    embed_model: str = ""
    # Live ermittelte Dimensionen dynamischer Embedding-Modelle (z.B. OpenRouter).
    embed_dimensions: dict[str, int] = {}
    # Aktives Modell pro Media-Kategorie (image/music/tts/transcribe/video/vision).
    # Resolver: hydrahive.llm.media_models.get_media_model
    media_models: dict[str, str] = {}
    # Lokale Media-Generierungs-Backends (ComfyUI, Switch-Wrapper).
    # Struktur: docs/specs/local-video-backends.md. Verwaltet über /api/media-backends.
    media_backends: list[dict] = []
    # Lehren mit Beleg (docs/specs/lehren-mit-beleg.md 10a): "" = wie Chat, "off" = aus, sonst Modell-ID.
    lessons_model: str = ""


def _load() -> dict:
    if not settings.llm_config.exists():
        return {"providers": [], "default_model": ""}
    return json.loads(settings.llm_config.read_text())


def _save(data: dict) -> None:
    settings.llm_config.parent.mkdir(parents=True, exist_ok=True)
    settings.llm_config.write_text(json.dumps(data, indent=2))


@router.get("", dependencies=[Depends(require_admin)])
def get_config() -> dict:
    return _load()


def _ensure_master_for(username: str) -> str | None:
    """Fehlenden Master des handelnden Admins mit dem jetzt gesetzten Standardmodell nachziehen.

    Erststart-Assistent E3 (docs/specs/erststart-assistent.md): Ohne Sprachmodell legt ``ensure_master`` keinen
    Master an. Sobald das Standardmodell steht, kommt er hier dazu. Ein vorhandener Master bleibt, wie er ist.
    Fehler hier dürfen das Speichern der Einstellungen nicht scheitern lassen.
    """
    from hydrahive.agents import bootstrap as agent_bootstrap
    try:
        return agent_bootstrap.ensure_master(username).get("id")
    except Exception as exc:  # noqa: BLE001 – Speichern ist schon passiert, nur protokollieren
        logger.warning("Master für '%s' nach LLM-Einrichtung nicht nachgezogen: %s", username, exc)
        return None


@router.put("")
async def update_config(
    cfg: LlmConfig,
    auth: Annotated[tuple[str, str], Depends(require_admin)] = None,
    allow_clear: bool = False,
) -> dict:
    old = _load()
    # Schutz (20.10.2026): Die Admin-Seite startet mit einem leeren Platzhalter. Eine Änderung vor dem Laden
    # schickte keine Anbieter mit und löschte damit alle. Alle Anbieter entfernen geht nur noch ausdrücklich.
    if old.get("providers") and not cfg.providers and not allow_clear:
        raise coded(status.HTTP_409_CONFLICT, "llm_config_would_clear")
    old_model = old.get("embed_model", "")
    data = cfg.model_dump()
    # Serverseitig ermittelte Werte niemals aus dem Request übernehmen.
    dimensions = dict(old.get("embed_dimensions") or {})
    data["embed_dimensions"] = dimensions
    new_model = data.get("embed_model", "")
    if new_model and new_model != old_model:
        available = {m.id for m in await registry.list_models("embed")}
        if new_model not in available:
            raise coded(status.HTTP_400_BAD_REQUEST, "embed_model_unavailable")
        from hydrahive.llm import embed
        try:
            dim = await embed.ensure_model_dimension(new_model)
        except RuntimeError as exc:
            raise coded(status.HTTP_400_BAD_REQUEST, "embed_model_probe_failed", message=str(exc))
        dimensions[new_model] = dim
        data["embed_dimensions"] = dimensions
    _save(data)
    registry.invalidate()
    if new_model != old_model:
        from hydrahive.db import mirror
        await mirror.on_embed_model_change(new_model)
    if auth and data.get("default_model") and data.get("providers"):
        _ensure_master_for(auth[0])
    return data


class TestRequest(BaseModel):
    model: str | None = None


class DefaultReq(BaseModel):
    model: str = Field(default="", max_length=200)


@router.put("/default/{purpose}")
def set_default_model(
    purpose: str,
    req: DefaultReq,
    auth: Annotated[tuple[str, str], Depends(require_admin)],
) -> dict:
    """Nur das Modell EINES Zwecks setzen (chat, embed, image, …, lessons) – der Rest der Datei bleibt unberührt."""
    if purpose not in _config._PURPOSE_KEYS:
        raise coded(status.HTTP_400_BAD_REQUEST, "unknown_purpose")
    if purpose == "embed":
        raise coded(status.HTTP_400_BAD_REQUEST, "embed_needs_full_save")      # braucht die Dimensions-Prüfung
    _config.set_default(purpose, req.model.strip())
    registry.invalidate()
    if purpose == "chat" and req.model.strip():
        _ensure_master_for(auth[0])
    return {"purpose": purpose, "model": req.model.strip()}


@router.post("/test", dependencies=[Depends(require_admin)])
async def test_connection(req: TestRequest) -> dict:
    try:
        result = await llm_client.complete(
            messages=[{"role": "user", "content": "Reply with exactly one word: OK"}],
            model=req.model or None,
            max_tokens=10,
        )
        return {"ok": True, "response": result.strip()}
    except Exception as e:
        raise coded(status.HTTP_400_BAD_REQUEST, "llm_test_failed", message=str(e))


@router.get("/minimax/usage")
async def minimax_usage(_: Annotated[tuple[str, str], Depends(require_auth)]) -> dict:
    """MiniMax token_plan/remains pro Modell. Auch für non-admin sichtbar — nur Quota-Info."""
    return await fetch_minimax_usage()


@router.get("/anthropic/rate-limits")
def anthropic_rate_limits(_: Annotated[tuple[str, str], Depends(require_auth)]) -> dict:
    """Anthropic OAuth Rate-Limits. Für alle User sichtbar — zeigt 5h/7d Utilization."""
    return get_oauth_rate_limits()


@router.get("/codex/usage")
async def codex_usage(_: Annotated[tuple[str, str], Depends(require_auth)]) -> dict:
    """Codex Plan-Usage (5h/7d) aus der ChatGPT-OAuth. Ausgeblendet wenn kein OAuth aktiv."""
    return await fetch_codex_usage()


@router.get("/openrouter/credits")
async def openrouter_credits(_: Annotated[tuple[str, str], Depends(require_auth)]) -> dict:
    """OpenRouter Restguthaben. Ausgeblendet wenn kein Key gesetzt."""
    return await fetch_openrouter_credits()


@router.get("/effort-levels")
def effort_levels(
    model: str,
    _: Annotated[tuple[str, str], Depends(require_auth)],
) -> dict:
    """Erlaubte Reasoning-Tiefen für das konkrete Modell."""
    from hydrahive.llm.reasoning_effort import effort_levels_for_model
    return {"levels": list(effort_levels_for_model(model))}


@router.get("/models")
async def list_llm_models(
    modality: str | None = None,
    _: Annotated[tuple[str, str], Depends(require_auth)] = None,
) -> dict:
    """Kanonische Modell-Liste aus der Registry, optional nach Zweck gefiltert.
    Für ALLE Picker (require_auth, nicht admin-only). `default` = konfiguriertes
    Standard-Modell des Zwecks (für die Vorauswahl)."""
    entries = await registry.list_models(modality)
    if modality is None:
        purpose = "chat"
    elif modality in _config._PURPOSE_KEYS:
        purpose = modality
    else:
        purpose = None
    default = _config.get_default(purpose) if purpose else ""
    return {
        "default": default,
        # `default` ist der gespeicherte Wert, `selected` die passende ID der
        # Liste (z.B. text-embedding-3-small -> openai/text-embedding-3-small).
        # Die Auswahl muss `selected` anzeigen, sonst steht dort "Auswählen…".
        "selected": match_listed_id(default, [e.id for e in entries]),
        "models": [
            {"id": e.id, "label": e.label, "provider": e.provider,
             "purposes": sorted(e.purposes), "context_window": e.context_window,
             "is_free": e.is_free, "embed_dim": e.embed_dim}
            for e in entries
        ],
    }


# category → (Live-Lister, Config-Key für das aktive Modell)
_MEDIA_CATEGORY_KEY = {"video": "video", "image": "image", "audio": "music"}


@router.get("/media-models")
async def list_media_models(
    category: str,
    _: Annotated[tuple[str, str], Depends(require_auth)] = None,
) -> dict:
    """Live-Liste der Media-Generierungs-Modelle je Kategorie (OpenRouter), für
    Frontend-Picker (Atelier Regie/Video/Audio). `default` = konfiguriertes
    Modell der Kategorie. 5-Min-Cache in media_models. Ohne Key → leere Liste.

    category: 'video' | 'image' | 'audio'.
    """
    from hydrahive.llm import media_models
    cfg_key = _MEDIA_CATEGORY_KEY.get(category)
    if cfg_key is None:
        raise coded(status.HTTP_400_BAD_REQUEST, "unknown_category")
    if category == "video":
        models = await media_models.list_video_models()
    elif category == "image":
        models = await media_models.list_image_models()
    else:  # audio
        models = await media_models.list_audio_models()

    # Lokale Backends (ComfyUI/Switch-Wrapper) dazumischen — gruppiert für das UI.
    # Jedes lokale Modell trägt "provider" (Backend-Name) für die Gruppierung.
    if category in ("video", "image"):
        local = await _local_media_models(category)
        models = list(models) + local

    return {
        "default": media_models.get_media_model(cfg_key),
        # Roh gespeicherter Wert (kann `openrouter/…` tragen) gegen die Liste
        # abgleichen — `default` ist bereits entpräfixt und mit Fallback belegt.
        "selected": match_listed_id(
            _configured_media_value(cfg_key), [m.get("id", "") for m in models],
        ),
        "models": models,
    }


def _configured_media_value(cfg_key: str) -> str:
    """Tatsächlich gespeicherter Wert, ohne Präfix-Kürzung und ohne Fallback."""
    return ((_config.load_config().get("media_models") or {}).get(cfg_key) or "").strip()


async def _local_media_models(category: str) -> list[dict]:
    """Sammelt Modelle/Workflows aller konfigurierten lokalen Media-Backends.

    Best-effort: ein offline/fehlerhaftes Backend liefert einfach nichts, ohne
    die Liste zu killen. Nur Modelle der passenden Kategorie.
    """
    from hydrahive.llm._config import load_config
    from hydrahive.llm.video_backends._registry import _backend_for_type
    out: list[dict] = []
    cfg = load_config()
    for b in cfg.get("media_backends", []) or []:
        backend = _backend_for_type(b.get("type", ""))
        if backend is None:
            continue
        try:
            vms = await backend.list_models(b)
        except Exception:
            continue
        for m in vms:
            if m.category != category:
                continue
            out.append({
                "id": m.id, "name": m.name, "provider": b.get("name", b.get("id", "")),
                "durations": m.durations, "aspect_ratios": m.aspect_ratios,
                "frame_images": m.frame_images, "local": True,
            })
    return out
