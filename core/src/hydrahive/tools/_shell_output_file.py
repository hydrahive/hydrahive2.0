"""Volle shell_exec-Ausgabe als Datei im Workspace (Ziel review-dez-2026-nacharbeit.md, Punkt 1 b/d).

- Größengrenze: höchstens MAX_COPY Bytes je Datei. Darüber Anfang (30 %) + Ende (70 %), dazwischen ein Hinweis.
- Schwärzung: dieselben Secret-WERTE wie beim Tool-Ergebnis (runner/dispatcher: System + Agent + Nutzer, hier über
  ``redaction.egress_secrets``) plus die Secret-MUSTER (``redaction.SECRET_PATTERNS``). Die Datei wird stückweise
  geschrieben, nie komplett in den Speicher gelesen; ein Überlapp sorgt dafür, dass ein Secret an einer Stückgrenze
  trotzdem erkannt wird. Bytes werden mit ``surrogateescape`` exakt erhalten (Binärausgabe wächst nicht).
- Zusätzlich eine ``.gitignore`` im Ordner, damit ``git add -A`` die Dateien nicht mitnimmt.
- Nur die letzten KEEP_FILES Läufe (stdout+stderr eines Laufs zusammen) bleiben liegen.

Folge-Fix #896 (Ziel review-dez-2026-teil2.md, Punkt 1): ist ``.hydrahive`` oder ``.hydrahive/shell-output`` ein
Symlink oder zeigt der Ordner aus dem Workspace heraus → nichts schreiben, nichts löschen (N1). Der Überlapp wächst mit
dem längsten Secret-Wert (M1). An den Schnittkanten Anfang/Ende wird ein Fenster ±Überlapp mit Werten UND Mustern
geprüft; ein Treffer über der Kante wird komplett weggelassen (M2).
"""
from __future__ import annotations

import codecs
import contextvars
import logging
import os
import stat
from pathlib import Path
from typing import IO, Callable, Iterable, Iterator

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path(".hydrahive") / "shell-output"
KEEP_FILES = 20
#: Obergrenze der Kopie je Strom (Bytes).
MAX_COPY = 50 * 1024 * 1024
HEAD_SHARE = 0.3
CHUNK = 1024 * 1024
#: Mindest-Rückhalt am Stückende. Wächst je Lauf auf längster Secret-Wert + OVERLAP_RESERVE (M1), damit auch lange
#: Werte (Schlüssel) über eine Stückgrenze sicher erkannt werden.
OVERLAP = 16 * 1024
OVERLAP_RESERVE = 1024
#: Kürzestes Secret-Bruchstück, das an den Schnittkanten (Anfang/Ende-Grenze) nicht stehen bleiben darf.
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
        self.overlap = max(OVERLAP, (len(self.values[0]) + OVERLAP_RESERVE) if self.values else 0)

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

    def crossing(self, f: IO[bytes], edge: int, size: int) -> tuple[int, int] | None:
        """Treffer (Wert oder Muster), der über die Byte-Position ``edge`` reicht, als Byte-Bereich – sonst None.
        Geprüft wird das Fenster edge ± overlap (M2)."""
        lo, hi = max(0, edge - self.overlap), min(size, edge + self.overlap)
        f.seek(lo)
        raw = f.read(hi - lo)
        text = raw.decode("utf-8", errors="surrogateescape")       # Byte-genau umkehrbar

        def at(i: int) -> int:
            return lo + len(text[:i].encode("utf-8", errors="surrogateescape"))

        for s, e in self.spans(text):
            bs, be = at(s), at(e)
            if bs < edge < be:
                return bs, be
        return None

    def stream(self, pieces: Iterable[str]) -> Iterator[str]:
        buf = ""
        for piece in pieces:
            buf += piece
            if len(buf) <= 2 * self.overlap:
                continue
            spans = self.spans(buf)
            cut = len(buf) - self.overlap
            for s, e in spans:                     # Treffer über der Grenze bleiben komplett im Rückhalt
                if s < cut < e:
                    cut = s
            yield self.apply(buf[:cut], [sp for sp in spans if sp[1] <= cut])
            buf = buf[cut:]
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


def _write(dst: IO[bytes], f: IO[bytes], red: _Redactor, start: int, stop: int) -> None:
    for text in red.stream(_pieces(f, start, stop)):
        dst.write(text.encode("utf-8", errors="surrogateescape"))


def _write_cut(dst: IO[bytes], f: IO[bytes], red: _Redactor, size: int, head: int, tail: int) -> None:
    """Anfang [0, head) + Hinweis + Ende [size-tail, size). Reicht ein Treffer über eine Schnittkante, wird die Kante
    auf den Treffer verschoben und an seiner Stelle der Platzhalter geschrieben – so bleibt kein Bruchstück stehen."""
    tail_start = size - tail
    hit = red.crossing(f, head, size)
    head_stop = hit[0] if hit else head
    _write(dst, f, red, 0, head_stop)
    if hit:
        dst.write(PLACEHOLDER.encode())
    dst.write(_GAP.format(n=tail_start - head, limit=MAX_COPY).encode())
    hit = red.crossing(f, tail_start, size)
    if hit:
        dst.write(PLACEHOLDER.encode())
        tail_start = hit[1]
    _write(dst, f, red, tail_start, size)


def _cleanup(target_dir: Path) -> None:
    """Nur die letzten KEEP_FILES Läufe behalten (Dateien ``<run_id>.<strom>.log``, je Lauf gruppiert). Gelöscht
    werden ausschließlich reguläre Dateien – nie Symlinks oder deren Ziele (N1/N4)."""
    runs: dict[str, list[tuple[Path, float]]] = {}
    for p in target_dir.glob("*.log"):
        try:
            st = p.lstat()
        except OSError:
            continue
        if stat.S_ISREG(st.st_mode):
            runs.setdefault(p.name.split(".", 1)[0], []).append((p, st.st_mtime))
    order = sorted(runs.values(), key=lambda files: max(m for _, m in files), reverse=True)
    for files in order[KEEP_FILES:]:
        for p, _ in files:
            p.unlink(missing_ok=True)


def _safe_dir(cwd: Path) -> Path | None:
    """Ablageordner im Workspace – oder None, wenn ein Teil davon ein Symlink ist bzw. der Ordner (aufgelöst) nicht
    im Workspace liegt. Der Workspace selbst darf ein Symlink sein."""
    base = cwd.resolve()
    target_dir = cwd / OUTPUT_DIR
    parts = [cwd / OUTPUT_DIR.parts[0], target_dir]
    if any(p.is_symlink() for p in parts):
        return None
    for p in parts:
        try:
            p.mkdir(exist_ok=True)
        except FileExistsError:
            return None                            # dort liegt eine Datei statt eines Ordners
        if p.is_symlink() or not p.is_dir():
            return None
    if not target_dir.resolve().is_relative_to(base):
        return None
    return target_dir


def _open_new(path: Path, *, exclusive: bool = False) -> IO[bytes]:
    """Datei zum Schreiben öffnen, ohne einem Symlink zu folgen."""
    flags = os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | (os.O_EXCL if exclusive else os.O_TRUNC)
    return os.fdopen(os.open(path, flags, 0o600), "wb")


def save_full(f: IO[bytes], cwd: Path, run_id: str, name: str) -> str | None:
    """Temp-Datei geschwärzt und auf MAX_COPY begrenzt nach <cwd>/.hydrahive/shell-output kopieren (synchron –
    der Aufrufer läuft in asyncio.to_thread)."""
    try:
        provider = _secrets.get()
        if provider is None:
            from hydrahive.credentials.redaction import secret_values
            provider = secret_values
        red = _Redactor(provider())
        target_dir = _safe_dir(cwd)
        if target_dir is None:
            logger.warning("shell_exec: Ablage %s ist ein Symlink oder liegt außerhalb des Workspace – volle "
                           "Ausgabe nicht gespeichert", cwd / OUTPUT_DIR)
            return None
        ignore = target_dir / ".gitignore"
        if not ignore.is_symlink() and not ignore.exists():
            try:
                with _open_new(ignore, exclusive=True) as g:
                    g.write(b"# shell_exec-Ausgaben: nie ins Repo\n*\n")
            except FileExistsError:
                pass
        target = target_dir / f"{run_id}.{name}.log"
        size = f.seek(0, os.SEEK_END)
        with _open_new(target) as dst:
            if size <= MAX_COPY:
                _write(dst, f, red, 0, size)
            else:
                gap_len = len(_GAP.format(n=size, limit=MAX_COPY).encode())
                budget = MAX_COPY - gap_len - 2 * _SLACK
                head = int(budget * HEAD_SHARE)
                _write_cut(dst, f, red, size, head, budget - head)
        _cleanup(target_dir)
        return str(target)
    except Exception:  # noqa: BLE001 – die Kopie ist ein Zusatz; ohne sie bleibt das Ergebnis (Ende) erhalten
        logger.warning("shell_exec: volle Ausgabe nicht speicherbar", exc_info=True)
        return None
