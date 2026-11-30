"""ZIP der Browser-Erweiterung zum Herunterladen (Zieldokument browser-erweiterung.md §5.5).

Das ZIP wird beim Abruf aus dem Ordner ``browser-extension/`` der installierten Version gebaut: keine Datei im Repo, kein
Build-Schritt, und es passt immer zum installierten Kern. Nicht hinein kommen ``tests/``, ``package.json`` und versteckte
Dateien oder Ordner. Symlinks werden nie gefolgt (nichts außerhalb des Ordners wird ausgeliefert).
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

# Repo-Wurzel wie api/version.py (…/core/src/hydrahive/browser/package.py → vier Ebenen nach oben).
EXTENSION_DIR = Path(__file__).resolve().parents[4] / "browser-extension"

TOP_DIR = "hydrahive-browser-extension"
_EXCLUDED_DIRS = frozenset({"tests"})
_EXCLUDED_FILES = frozenset({"package.json"})
_VERSION = re.compile(r"^[0-9]{1,5}(\.[0-9]{1,5}){0,3}$")   # wie Chrome: 1 bis 4 Glieder, je 0–65535
_FIXED_TIME = (2026, 1, 1, 0, 0, 0)                 # gleiche Eingabe → gleiche Bytes


class ExtensionMissing(RuntimeError):
    """Ordner oder Manifest fehlen bzw. sind unbrauchbar."""


@dataclass(frozen=True)
class BuiltZip:
    filename: str
    data: bytes


def _version(root: Path) -> str:
    try:
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ExtensionMissing("manifest.json fehlt oder ist kein JSON") from exc
    version = manifest.get("version") if isinstance(manifest, dict) else None
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise ExtensionMissing("manifest.json ohne gültige Version")
    return version


def _walk(root: Path) -> list[Path]:
    """Alle Einträge unterhalb von root. Ein nicht lesbarer Ordner ist ein Fehler, kein stilles Auslassen
    (sonst bekäme der Nutzer eine unvollständige Erweiterung); ``rglob`` würde ihn verschweigen."""
    found: list[Path] = []
    stack = [root]
    while stack:
        try:
            entries = sorted(stack.pop().iterdir())
        except OSError as exc:
            raise ExtensionMissing("Ordner nicht lesbar") from exc
        for entry in entries:
            found.append(entry)
            if entry.is_dir() and not entry.is_symlink():
                stack.append(entry)
    return sorted(found)


def _files(root: Path) -> list[Path]:
    found: list[Path] = []
    for path in _walk(root):
        rel = path.relative_to(root)
        if path.is_symlink() or not path.is_file():
            continue
        if any(part.startswith(".") or part in _EXCLUDED_DIRS for part in rel.parts[:-1]):
            continue
        if rel.name.startswith(".") or (len(rel.parts) == 1 and rel.name in _EXCLUDED_FILES):
            continue
        found.append(path)
    return found


def build_zip() -> BuiltZip:
    root = EXTENSION_DIR
    if not root.is_dir():
        raise ExtensionMissing("Ordner browser-extension fehlt")
    version = _version(root)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in _files(root):
            info = zipfile.ZipInfo(f"{TOP_DIR}/{path.relative_to(root).as_posix()}", date_time=_FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            try:
                content = path.read_bytes()
            except OSError as exc:
                raise ExtensionMissing("Datei nicht lesbar") from exc
            archive.writestr(info, content)
    return BuiltZip(filename=f"{TOP_DIR}-{version}.zip", data=buffer.getvalue())
