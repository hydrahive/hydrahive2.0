#!/usr/bin/env python3
"""Dateigrößen-Wächter: die 250-Zeilen-Regel aus CONTRIBUTING.md („Datei-Größen“).

Aufruf in CI:  python3 scripts/check_file_size.py
Bestand neu schreiben (nur bewusst, z. B. nach einem Split):  python3 scripts/check_file_size.py --update-baseline

Geprüft werden core/src/**/*.py und frontend/src/**/*.ts(x). Dateien, die schon zu groß sind, stehen mit ihrer
Zeilenzahl in scripts/file_size_baseline.json. Gemeldet wird NUR:
  - eine neue Überschreitung (Datei über dem Limit, nicht im Bestand),
  - eine Bestandsdatei, die weiter wächst (mehr Zeilen als im Bestand).
Modus über FILE_SIZE_GUARD_MODE: warn (Default, Exit 0) | block (Exit 1 bei Befund). Das Skript liest nur Dateien
und schreibt nur nach stdout bzw. in die Step-Summary (außer mit --update-baseline).
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

LIMIT = 250
REPO = Path(__file__).resolve().parents[1]
BASELINE = REPO / "scripts" / "file_size_baseline.json"
# (Ordner relativ zum Repo, Dateiendungen)
ROOTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("core/src", (".py",)),
    ("frontend/src", (".ts", ".tsx")),
)
_SKIP_DIRS = {"node_modules", "__pycache__", ".venv", "dist", "build"}


@dataclass
class Result:
    new: dict[str, int] = field(default_factory=dict)           # Pfad -> Zeilen
    grown: dict[str, tuple[int, int]] = field(default_factory=dict)  # Pfad -> (Bestand, jetzt)
    shrunk_below: list[str] = field(default_factory=list)      # Bestand, inzwischen unter dem Limit
    known: int = 0                                              # Bestandsdateien ohne Wachstum

    @property
    def violation(self) -> bool:
        return bool(self.new or self.grown)


def count_lines(path: Path) -> int:
    with path.open("rb") as handle:
        return sum(1 for _ in handle)


def scan(repo: Path, roots=ROOTS) -> dict[str, int]:
    """Zeilenzahl aller geprüften Dateien (Pfad relativ zum Repo, mit /)."""
    sizes: dict[str, int] = {}
    for rel, exts in roots:
        base = repo / rel
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if path.suffix not in exts or not path.is_file():
                continue
            if _SKIP_DIRS.intersection(path.relative_to(base).parts):
                continue
            sizes[path.relative_to(repo).as_posix()] = count_lines(path)
    return sizes


def evaluate(sizes: dict[str, int], baseline: dict[str, int], limit: int = LIMIT) -> Result:
    result = Result()
    for path, lines in sorted(sizes.items()):
        if lines <= limit:
            if path in baseline:
                result.shrunk_below.append(path)
            continue
        if path not in baseline:
            result.new[path] = lines
        elif lines > baseline[path]:
            result.grown[path] = (baseline[path], lines)
        else:
            result.known += 1
    return result


def message(result: Result, limit: int = LIMIT) -> str:
    lines: list[str] = []
    if not result.violation:
        lines.append(f"Keine neue oder wachsende Datei über {limit} Zeilen ({result.known} Bestandsdatei(en) unverändert).")
    for path, count in result.new.items():
        lines.append(f"NEU zu groß: {path} – {count} Zeilen (Limit {limit}).")
    for path, (old, now) in result.grown.items():
        lines.append(f"WÄCHST: {path} – {old} → {now} Zeilen (Bestand, Limit {limit}).")
    if result.violation:
        lines.append("WARUM: CONTRIBUTING.md „Datei-Größen“ – eine Datei = eine Verantwortung, Hard-Limit ~250 Zeilen.")
        lines.append("BEHEBEN: Datei aufteilen statt weiterschreiben. Bestand nur bewusst neu schreiben: "
                     "python3 scripts/check_file_size.py --update-baseline")
    if result.shrunk_below:
        lines.append(f"Hinweis: {len(result.shrunk_below)} Bestandsdatei(en) jetzt unter dem Limit – "
                     "Eintrag kann aus dem Bestand: " + ", ".join(result.shrunk_below))
    return "\n".join(lines)


def exit_code(result: Result, mode: str) -> int:
    return 1 if result.violation and (mode or "").strip().lower() == "block" else 0


def load_baseline(path: Path = BASELINE) -> dict[str, int]:
    if not path.is_file():
        return {}
    return {str(k): int(v) for k, v in json.loads(path.read_text(encoding="utf-8")).get("files", {}).items()}


def write_baseline(sizes: dict[str, int], path: Path = BASELINE, limit: int = LIMIT) -> int:
    over = {p: n for p, n in sorted(sizes.items()) if n > limit}
    data = {"limit": limit, "hinweis": "Bestand der Dateien über dem Limit (scripts/check_file_size.py).",
            "files": over}
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(over)


def main(argv: list[str]) -> int:
    sizes = scan(REPO)
    if "--update-baseline" in argv[1:]:
        count = write_baseline(sizes)
        sys.stdout.write(f"Bestand geschrieben: {count} Datei(en) über {LIMIT} Zeilen → {BASELINE.relative_to(REPO)}\n")
        return 0
    result = evaluate(sizes, load_baseline())
    mode = os.environ.get("FILE_SIZE_GUARD_MODE", "warn")
    text = message(result)
    if result.violation:
        level = "error" if exit_code(result, mode) else "warning"
        for path in [*result.new, *result.grown]:
            sys.stdout.write(f"::{level} file={path},title=Dateigröße::{path} über {LIMIT} Zeilen (neu oder wachsend)\n")
    sys.stdout.write(text + "\n")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(f"### Dateigrößen-Wächter ({mode})\n\n```\n{text}\n```\n")
    return exit_code(result, mode)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
