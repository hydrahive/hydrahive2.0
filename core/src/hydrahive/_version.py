"""Core-Version: eine Quelle, ``version`` in ``core/pyproject.toml``. Hier steht keine Zahl.

Laufzeit: Paket-Metadaten (``pip install -e core`` legt sie an; der Updater installiert neu, sobald sich
``pyproject.toml`` ändert). Ohne installiertes Paket (reiner Quellbaum): ``pyproject.toml`` direkt lesen.
Geht beides nicht, bricht der Start laut ab. Eine stille Ersatzzahl würde die Mindestversion-Prüfung der Module
(``modules/loader.py``) aushebeln.
"""
from __future__ import annotations

import tomllib
from importlib import metadata
from pathlib import Path

_PACKAGE = "hydrahive-core"
_PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


def _read() -> str:
    try:
        return metadata.version(_PACKAGE)
    except metadata.PackageNotFoundError:
        pass
    try:
        return str(tomllib.loads(_PYPROJECT.read_text(encoding="utf-8"))["project"]["version"])
    except (OSError, KeyError, tomllib.TOMLDecodeError) as exc:
        raise RuntimeError(
            f"Core-Version nicht ermittelbar: Paket {_PACKAGE!r} nicht installiert und {_PYPROJECT} nicht lesbar"
        ) from exc


__version__ = _read()
