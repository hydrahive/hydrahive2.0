"""Fester Katalog der Local-Media-Zusatzmodelle (installer/local-media-models.json).

Eine Quelle der Wahrheit für Shell und Python: Der root-Dienst
(installer/local-media-ctl.sh) liest dieselbe Datei. Geladen wird nur, was hier
steht und die Regeln besteht — nie eine URL oder ein Pfad aus einer Anfrage.
Die Regeln müssen mit installer/lib/local-media-catalog.py übereinstimmen
(Test: test_local_media_models.py).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from hydrahive.settings import settings

ALLOWED_DIRS = frozenset({"checkpoints", "diffusion_models", "text_encoders", "clip_vision", "vae"})
URL_PREFIX = "https://huggingface.co/"
ID_RE = re.compile(r"[a-z0-9][a-z0-9.-]{0,47}")
_FILE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
_SHA_RE = re.compile(r"[0-9a-f]{64}")


def catalog_path() -> Path:
    rel = Path("installer") / "local-media-models.json"
    p = settings.base_dir / rel
    if p.exists():
        return p
    return Path(__file__).resolve().parents[4] / rel


def _media_root() -> Path:
    from hydrahive.system.local_media_status import _media_root as root
    return root()


def entry_ok(m: object) -> bool:
    if not isinstance(m, dict):
        return False
    url, size = m.get("url"), m.get("size_bytes")
    return bool(
        isinstance(m.get("id"), str) and ID_RE.fullmatch(m["id"])
        and isinstance(m.get("name"), str) and isinstance(m.get("license"), str)
        and isinstance(url, str) and url.startswith(URL_PREFIX)
        and not any(c.isspace() or c in "'\"`$\\" for c in url)
        and m.get("dir") in ALLOWED_DIRS
        and isinstance(m.get("file"), str) and _FILE_RE.fullmatch(m["file"]) and ".." not in m["file"]
        and isinstance(size, int) and not isinstance(size, bool) and size > 0
        and isinstance(m.get("sha256"), str) and _SHA_RE.fullmatch(m["sha256"])
    )


def load_catalog() -> list[dict]:
    try:
        data = json.loads(catalog_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    models = data.get("models", []) if isinstance(data, dict) else []
    return [m for m in models if entry_ok(m)]


def find_model(model_id: str) -> dict | None:
    return next((m for m in load_catalog() if m["id"] == model_id), None)


def is_present(model: dict) -> bool:
    """Datei in voller Größe da und vom Dienst nach Prüfsumme als gut markiert."""
    root = _media_root() / "models"
    target = root / model["dir"] / model["file"]
    marker = root / ".catalog" / model["id"]
    try:
        return (
            target.stat().st_size == model["size_bytes"]
            and marker.read_text(encoding="utf-8").strip() == model["sha256"]
        )
    except OSError:
        return False


def public_view(model: dict, *, loading: bool) -> dict:
    """Katalogeintrag fürs Frontend (ohne URL und Prüfsumme) mit Status."""
    state = "loading" if loading else ("present" if is_present(model) else "missing")
    return {
        "id": model["id"], "name": model["name"], "purpose": model.get("purpose", ""),
        "size_bytes": model["size_bytes"], "license": model["license"], "state": state,
    }
