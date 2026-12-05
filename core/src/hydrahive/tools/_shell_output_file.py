"""Volle shell_exec-Ausgabe als Datei im Workspace (Ziel review-dez-2026-nacharbeit.md, Punkt 1 b/d).

- Größengrenze: höchstens MAX_COPY Bytes je Datei. Darüber Anfang (30 %) + Ende (70 %), dazwischen ein Hinweis.
- Schwärzung: dieselben Secret-WERTE wie beim Tool-Ergebnis (runner/dispatcher: System + Agent + Nutzer, hier über
  ``redaction.egress_secrets``) plus die Secret-MUSTER (``redaction.SECRET_PATTERNS``). Die Datei wird stückweise
  geschrieben, nie komplett in den Speicher gelesen; ein Überlapp sorgt dafür, dass ein Secret an einer Stückgrenze
  trotzdem erkannt wird. Bytes werden mit ``surrogateescape`` exakt erhalten (Binärausgabe wächst nicht).
- Zusätzlich eine ``.gitignore`` im Ordner, damit ``git add -A`` die Dateien nicht mitnimmt.
- Nur die letzten KEEP_FILES Dateien bleiben liegen.
"""
from __future__ import annotations

import codecs
import contextvars
import logging
import os
from pathlib import Path
from typing import IO, Callable, Iterable, Iterator

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path(".hydrahive") / "shell-output"
KEEP_FILES = 20
#: Obergrenze der Kopie je Strom (Bytes).
MAX_COPY = 50 * 1024 * 1024
HEAD_SHARE = 0.3
CHUNK = 1024 * 1024
#: Rückhalt am Stückende: so lang darf ein Secret höchstens sein, damit es über eine Stückgrenze sicher erkannt wird.
OVERLAP = 16 * 1024
#: Kürzeste Secret-Bruchstücke, die an den Schnittkanten (Anfang/Ende-Grenze) noch geschwärzt werden.
MIN_FRAGMENT = 6
PLACEHOLDER = "[REDACTED]"
_SLACK = 64                                   # Platz für Platzhalter an den Schnittkanten
_GAP = "\n\n[... {n} Bytes in der Mitte ausgelassen – Grenze {limit} Bytes ...]\n\n"

#: Liefert die Secret-Werte des laufenden Aufrufs (shell._execute setzt das; lazy, nur wenn wirklich gespeichert wird).
_secrets: contextvars.ContextVar[Callable[[], Iterable[str]] | None] = contextvars.ContextVar(
    "shell_output_secrets", default=None)


def use_secrets(provider: Callable[[], Iterable[str]]) -> contextvars.Token:
    return _secrets.set(provider)


def reset_secrets(token: contextvars.Token) -> None:
    _secrets.reset(token)


class _Redactor:
    def __init__(self, secrets: Iterable[str]) -> None:
        from hydrahive.credentials import redaction
        self.values = sorted({s for s in secrets if s and len(s) >= redaction.MIN_SECRET_LEN}, key=len, reverse=True)
        self.patterns = (*redaction.SECRET_PATTERNS, *redaction._EXTRA_PATTERNS)

    def spans(self, text: str) -> list[tuple[int, int]]:
        found: list[tuple[int, int]] = []
        for s in self.values:
            i = text.find(s)
            while i >= 0:
                found.append((i, i + len(s)))
                i = text.find(s, i + len(s))
        for p in self.patterns:
            found.extend(m.span() for m in p.finditer(text) if m.end() > m.start())
        merged: list[tuple[int, int]] = []
        for s, e in sorted(found):
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        return merged

    def apply(self, text: str, spans: list[tuple[int, int]]) -> str:
        out, pos = [], 0
        for s, e in spans:
            out += [text[pos:s], PLACEHOLDER]
            pos = e
        out.append(text[pos:])
        return "".join(out)

    def cut_fragments(self, text: str, *, start: bool, end: bool) -> str:
        """An Schnittkanten kann ein Secret halbiert sein: Bruchstücke (Ende eines Secrets am Anfang bzw. Anfang
        eines Secrets am Ende) schwärzen."""
        for s in self.values:
            for k in range(len(s) - 1, MIN_FRAGMENT - 1, -1):
                if start and text.startswith(s[-k:]):
                    text, start = PLACEHOLDER + text[k:], False
                if end and text.endswith(s[:k]):
                    text, end = text[:-k] + PLACEHOLDER, False
        return text

    def stream(self, pieces: Iterable[str], *, cut_start: bool, cut_end: bool) -> Iterator[str]:
        buf, first = "", True
        for piece in pieces:
            buf += piece
            if first and buf:
                buf, first = self.cut_fragments(buf, start=cut_start, end=False), False
            if len(buf) <= 2 * OVERLAP:
                continue
            spans = self.spans(buf)
            cut = len(buf) - OVERLAP
            for s, e in spans:                     # Treffer über der Grenze bleiben komplett im Rückhalt
                if s < cut < e:
                    cut = s
            yield self.apply(buf[:cut], [sp for sp in spans if sp[1] <= cut])
            buf = buf[cut:]
        if first:
            buf = self.cut_fragments(buf, start=cut_start, end=False)
        buf = self.cut_fragments(buf, start=False, end=cut_end)
        yield self.apply(buf, self.spans(buf))


def _pieces(f: IO[bytes], start: int, stop: int) -> Iterator[str]:
    dec = codecs.getincrementaldecoder("utf-8")(errors="surrogateescape")
    f.seek(start)
    left = stop - start
    while left > 0:
        data = f.read(min(CHUNK, left))
        if not data:
            break
        left -= len(data)
        yield dec.decode(data)
    yield dec.decode(b"", final=True)


def _write(dst: IO[bytes], f: IO[bytes], red: _Redactor, start: int, stop: int, *, cut_start: bool,
           cut_end: bool) -> None:
    for text in red.stream(_pieces(f, start, stop), cut_start=cut_start, cut_end=cut_end):
        dst.write(text.encode("utf-8", errors="surrogateescape"))


def _cleanup(target_dir: Path) -> None:
    old = sorted(target_dir.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[KEEP_FILES:]
    for p in old:
        p.unlink(missing_ok=True)


def save_full(f: IO[bytes], cwd: Path, run_id: str, name: str) -> str | None:
    """Temp-Datei geschwärzt und auf MAX_COPY begrenzt nach <cwd>/.hydrahive/shell-output kopieren (synchron –
    der Aufrufer läuft in asyncio.to_thread)."""
    try:
        provider = _secrets.get()
        if provider is None:
            from hydrahive.credentials.redaction import secret_values
            provider = secret_values
        red = _Redactor(provider())
        target_dir = cwd / OUTPUT_DIR
        target_dir.mkdir(parents=True, exist_ok=True)
        ignore = target_dir / ".gitignore"
        if not ignore.exists():
            ignore.write_text("# shell_exec-Ausgaben: nie ins Repo\n*\n", encoding="utf-8")
        target = target_dir / f"{run_id}.{name}.log"
        size = f.seek(0, os.SEEK_END)
        with open(target, "wb") as dst:
            if size <= MAX_COPY:
                _write(dst, f, red, 0, size, cut_start=False, cut_end=False)
            else:
                gap_len = len(_GAP.format(n=size, limit=MAX_COPY).encode())
                budget = MAX_COPY - gap_len - 2 * _SLACK
                head = int(budget * HEAD_SHARE)
                tail = budget - head
                _write(dst, f, red, 0, head, cut_start=False, cut_end=True)
                dst.write(_GAP.format(n=size - head - tail, limit=MAX_COPY).encode())
                _write(dst, f, red, size - tail, size, cut_start=True, cut_end=False)
        _cleanup(target_dir)
        return str(target)
    except Exception:  # noqa: BLE001 – die Kopie ist ein Zusatz; ohne sie bleibt das Ergebnis (Ende) erhalten
        logger.warning("shell_exec: volle Ausgabe nicht speicherbar", exc_info=True)
        return None
