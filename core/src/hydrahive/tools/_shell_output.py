"""Klartext-Darstellung des shell_exec-Ergebnisses für das Modell (Ziel review-dez-2026.md, Auftrag 3).

Vorher ging das Dict per json.dumps ans Modell: mehrzeilige Ausgabe stand als eine Zeile mit ``\\n`` da. Jetzt
``exit_code`` vorn, dann die Abschnitte stdout/stderr mit echten Zeilenumbrüchen. Das Dict selbst bleibt
(Datenbank, Live-Anzeige); die Chat-Karte (frontend ShellExecCard) liest dieses Format für den gespeicherten Verlauf.
"""
from __future__ import annotations

STDOUT_MARK = "--- stdout ---"
STDERR_MARK = "--- stderr ---"


def render(out: dict) -> str:
    lines = [f"exit_code: {out.get('exit_code')}"]
    if out.get("timed_out"):
        lines.append("timed_out: true")
    for key in ("stdout_file", "stderr_file"):
        if out.get(key):
            lines.append(f"{key}: {out[key]}")
    lines += [STDOUT_MARK, str(out.get("stdout") or "").rstrip("\n")]
    stderr = str(out.get("stderr") or "")
    if stderr.strip():
        lines += [STDERR_MARK, stderr.rstrip("\n")]
    return "\n".join(lines)
