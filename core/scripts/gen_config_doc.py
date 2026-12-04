#!/usr/bin/env python3
"""Erzeugt oder prüft die Umgebungsvariablen-Referenz des Kerns."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from config_doc_ast import ENV_NAME, scan_file

ROOT = Path(__file__).resolve().parents[2]
DOC = Path("docs/CONFIG.md")
METADATA = Path("core/scripts/config_doc_data.json")
HEADER = """# Umgebungsvariablen des Kerns

<!-- Generiert mit python3 core/scripts/gen_config_doc.py — nicht von Hand bearbeiten. -->

Diese deutschsprachige Betriebsreferenz erfasst statisch erkennbare Zugriffe
auf `HH_*` aus `core/src`, einschließlich der Settings-Wrapper. Namen, die
nur in Kommentaren, Installationsskripten oder als Ausgaben an Kindprozesse
vorkommen, sind keine Konfigurationszugriffe des Kerns. Namen aus der
Shell-Sperrliste sind enthalten, weil der Kern sie zur Schwärzung einliest.
Die Erstfassung bleibt auf Deutsch: Sie richtet sich an den deutschsprachigen
Betrieb; eine englische Fassung folgt nach Ausbau der Beschreibungen.

Die Defaults stammen ausschließlich aus Literalen an den Fundstellen. `—`
bedeutet: kein explizites Literal gefunden. Mehrere Literale kommen von
unterschiedlichen Zugriffen oder der GUI-Registratur und sind keine Aussage zur
Reihenfolge. Ist ein GUI-Schlüssel angegeben, hat ein gespeicherter Override
bei der Auflösung über diesen Schlüssel Vorrang vor Umgebung und Default.
**Geheimnis** bedeutet: Weder Wert noch Default werden ausgegeben. Der
Generator liest keine laufende Umgebung und keine lokalen Konfigurationsdateien.

Beschreibungen stehen in `core/scripts/config_doc_data.json`. Neue Variablen
brauchen dort eine Beschreibung. Bestehende Lücken sind als Bestand erfasst;
den Namen beim Nachtragen aus der Bestandsliste entfernen.

| Name | Default (Literal) | Fundstellen | GUI-Override | Beschreibung |
| --- | --- | --- | --- | --- | --- |
"""


def _cell(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace("|", "&#124;").replace("\n", " ")


def _code(text: str) -> str:
    ticks = "`" * (1 + max(map(len, re.findall(r"`+", text)), default=0))
    inner = f" {text} " if "`" in text else text
    return f"{ticks}{inner}{ticks}".replace("|", "\\|")


def build(root: Path, descriptions: dict[str, str]) -> tuple[str, set[str]]:
    by_name = defaultdict(list)
    for path in sorted((root / "core/src").rglob("*.py")):
        for access in scan_file(path, root):
            by_name[access.name].append(access)
    if not by_name:
        raise ValueError("Keine HH_*-Zugriffe in core/src gefunden.")
    lines = [HEADER]
    for name, entries in sorted(by_name.items()):
        if any(entry.secret for entry in entries):
            defaults = "Geheimnis"
        else:
            defaults = "<br>".join(_code(x) for x in sorted({e.default for e in entries if e.default is not None}))
        gui = "<br>".join(_code(x) for x in sorted({e.gui_key for e in entries if e.gui_key}))
        # Nur Dateipfade, keine Zeilennummern: sie verrutschen bei jeder harmlosen Änderung und machen die Prüfung rot.
        locations = "<br>".join(_code(str(path)) for path in sorted({str(e.path) for e in entries}))
        description = _cell(descriptions.get(name, "").strip() or "Beschreibung fehlt")
        lines.append(f"| `{name}` | {defaults or '—'} | {locations} | {gui or '—'} | {description} |\n")
    return "".join(lines), set(by_name)


def undocumented_new(names: set[str], descriptions: dict[str, str], legacy: set[str]) -> set[str]:
    return {name for name in names - legacy if not descriptions.get(name, "").strip()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Aktualität und neue Beschreibungslücken prüfen")
    args = parser.parse_args()
    data = json.loads((ROOT / METADATA).read_text(encoding="utf-8"))
    descriptions = data["descriptions"]
    legacy = set(data["legacy_undocumented"])
    if any(not ENV_NAME.fullmatch(name) for name in legacy | descriptions.keys()):
        sys.stderr.write(f"Ungültiger Variablenname in {METADATA}.\n")
        return 1
    try:
        doc, names = build(ROOT, descriptions)
    except ValueError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    if not args.check:
        (ROOT / DOC).write_text(doc, encoding="utf-8")
        return 0
    missing = undocumented_new(names, descriptions, legacy)
    current = (ROOT / DOC).is_file() and (ROOT / DOC).read_bytes() == doc.encode("utf-8")
    if not current:
        sys.stderr.write(f"{DOC} fehlt oder ist veraltet. Neu erzeugen: python3 core/scripts/gen_config_doc.py\n")
    if missing:
        sys.stderr.write(f"Neue Variablen ohne Beschreibung in {METADATA}: {', '.join(sorted(missing))}\n")
    if missing or not current:
        return 1
    gaps = undocumented_new(names, descriptions, set())
    sys.stdout.write(f"{DOC} aktuell: {len(names)} Variablen, {len(gaps)} ohne Beschreibung.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
