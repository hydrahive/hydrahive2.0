"""Klartext-Darstellung des shell_exec-Ergebnisses für das Modell (Ziel review-dez-2026.md, Auftrag 3).

Vorher ging das Dict per json.dumps ans Modell: mehrzeilige Ausgabe stand als eine Zeile mit ``\\n`` da. Jetzt
``exit_code`` vorn, dann die Abschnitte stdout/stderr mit echten Zeilenumbrüchen. Das Dict selbst bleibt
(Datenbank, Live-Anzeige); die Chat-Karte (frontend ShellExecCard) liest dieses Format für den gespeicherten Verlauf.
"""
from __future__ import annotations

STDOUT_MARK = "--- stdout ---"
STDERR_MARK = "--- stderr ---"


#: Anteil am Anfang bei der Kürzung je Strom (wie runner/dispatcher._head_tail); Rest vom Ende.
HEAD_SHARE = 0.3
_CUT_NOTE = "\n[... {cut} Zeichen in der Mitte abgeschnitten — tool_result_max_chars={limit}]\n"
_NOTE_RESERVE = 120                    # Platz je Strom für den Hinweis


def _cap(text: str, n: int, limit: int) -> str:
    if len(text) <= n:
        return text
    head = int(n * HEAD_SHARE)
    tail = n - head
    return text[:head] + _CUT_NOTE.format(cut=len(text) - n, limit=limit) + (text[-tail:] if tail else "")


def _budgets(a: int, b: int, avail: int) -> tuple[int, int]:
    """Platz auf stdout (a Zeichen) und stderr (b Zeichen) verteilen: je die Hälfte, was einer nicht braucht,
    bekommt der andere."""
    if a + b <= avail:
        return a, b
    half = avail // 2
    if a <= half:
        return a, avail - a
    if b <= half:
        return avail - b, b
    return half, avail - half


def render(out: dict, max_chars: int = 0) -> str:
    """Klartext fürs Modell. Mit max_chars: jeder Strom wird für sich gekürzt (getrennte Budgets), damit das Gerüst
    (exit_code, Marken ``--- stdout ---``/``--- stderr ---``) nie in eine abgeschnittene Mitte fällt
    (Ziel review-dez-2026-nacharbeit.md, Punkt 1e)."""
    lines = [f"exit_code: {out.get('exit_code')}"]
    if out.get("timed_out"):
        lines.append("timed_out: true")
    for key in ("stdout_file", "stderr_file"):
        if out.get(key):
            lines.append(f"{key}: {out[key]}")
    stdout = str(out.get("stdout") or "").rstrip("\n")
    stderr = str(out.get("stderr") or "")
    stderr = stderr.rstrip("\n") if stderr.strip() else ""

    def join(o: str, e: str) -> str:
        return "\n".join([*lines, STDOUT_MARK, o, *([STDERR_MARK, e] if e else [])])

    text = join(stdout, stderr)
    if not max_chars or len(text) <= max_chars:
        return text
    avail = max_chars - len(join("", "x" if stderr else "")) - 2 * _NOTE_RESERVE
    if avail <= 0:                     # Grenze kleiner als das Gerüst: der Aufrufer kürzt wie bisher
        return text
    n_out, n_err = _budgets(len(stdout), len(stderr), avail)
    return join(_cap(stdout, n_out, max_chars), _cap(stderr, n_err, max_chars) if stderr else "")
