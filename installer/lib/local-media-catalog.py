#!/usr/bin/env python3
"""Zusatzmodell aus installer/local-media-models.json nachschlagen (nur stdlib).

Aufruf: local-media-catalog.py <katalog.json> <id>
Gibt bei Erfolg genau eine Zeile aus: url<TAB>dir<TAB>file<TAB>size_bytes<TAB>sha256
Exit 1 und keine Ausgabe, wenn die id unbekannt ist oder der Eintrag nicht den
Regeln entspricht (feste Quelle huggingface.co, Zielordner aus fester Liste,
Dateiname ohne Pfadanteile, Prüfsumme, Größe). Der root-Dienst lädt nur, was
diese Prüfung besteht. Die API prüft dieselben Regeln beim Laden des Katalogs.
"""
import json
import re
import sys

ALLOWED_DIRS = {"checkpoints", "diffusion_models", "text_encoders", "clip_vision", "vae"}
URL_PREFIX = "https://huggingface.co/"
ID_RE = re.compile(r"[a-z0-9][a-z0-9.-]{0,47}")
FILE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
SHA_RE = re.compile(r"[0-9a-f]{64}")


def entry_ok(m: object) -> bool:
    if not isinstance(m, dict):
        return False
    url = m.get("url")
    size = m.get("size_bytes")
    return (
        isinstance(m.get("id"), str) and bool(ID_RE.fullmatch(m["id"]))
        and isinstance(url, str) and url.startswith(URL_PREFIX)
        and not any(c.isspace() or c in "'\"`$\\" for c in url)
        and m.get("dir") in ALLOWED_DIRS
        and isinstance(m.get("file"), str) and bool(FILE_RE.fullmatch(m["file"]))
        and ".." not in m["file"]
        and isinstance(size, int) and not isinstance(size, bool) and size > 0
        and isinstance(m.get("sha256"), str) and bool(SHA_RE.fullmatch(m["sha256"]))
    )


def main(argv: list[str]) -> int:
    if len(argv) != 3 or not ID_RE.fullmatch(argv[2]):
        return 1
    try:
        with open(argv[1], encoding="utf-8") as fh:
            models = json.load(fh).get("models", [])
    except (OSError, ValueError, AttributeError):
        return 1
    for m in models:
        if isinstance(m, dict) and m.get("id") == argv[2]:
            if not entry_ok(m):
                return 1
            print("\t".join([m["url"], m["dir"], m["file"], str(m["size_bytes"]), m["sha256"]]))
            return 0
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
